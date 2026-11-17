"""
Import of the GPS HIRA workbook (Operations Rev02 layout), through the same
upload → dry-run preview → apply flow as the context registers.

Each sheet whose header row has 'Hazard' and 'Initial Probability' is an
assessment area (OH&S Head Office, Pre-work, Field Work …); the cover, matrix
and validation sheets are skipped. "Ref (source)" repeats across rows, so a row
is matched on its ENTRY ID (an app column on export) or, for a workbook
without IDs, on assessment + activity + hazard + hazardous event.
"""
import re
from datetime import datetime

from django.db import transaction

from apps.context.importer import _cell_text, _choice, _date, _eq, _owner, _score, _starts, norm
from apps.context.services import ContextServiceError
from .constants import Acceptance
from .models import Hazard, HazardAssessment
from .services import HAZARD_FIELDS, _snapshot, live_hazards, save_assessment, save_hazard

COLUMNS = [
    ('ref', _eq('ENTRY ID')),
    ('source_ref', _starts('REF')),
    ('activity', _starts('LOCATION')),
    ('hazard', _eq('HAZARD')),
    ('hazardous_event', _starts('HAZARDOUS EVENT')),
    ('causes', _starts('CAUSES')),
    ('consequences', lambda h: h.startswith('HUMAN INJURY') or h.startswith('CONSEQUENCE')),
    ('persons_exposed', _starts('PERSONS EXPOSED')),
    ('initial_probability', _starts('INITIAL PROBABILITY')),
    ('initial_effect', _starts('INITIAL EFFECT')),
    ('_initial_rating', _starts('INITIAL RATING')),
    ('preventive_controls', _starts('EXISTING PREVENTIVE')),
    ('protective_controls', _starts('EXISTING PROTECTIVE')),
    ('residual_probability', _starts('RESIDUAL PROBABILITY')),
    ('residual_effect', _starts('RESIDUAL EFFECT')),
    ('_residual_rating', _starts('RESIDUAL RATING')),
    ('_band', _eq('RISK BAND')),
    ('further_controls', _starts('FURTHER CONTROLS')),
    ('responsible_function', _starts('RESPONSIBLE FUNCTION')),
    ('review_status', _starts('REVIEW STATUS')),
    ('severity_basis', _starts('SEVERITY BASIS')),
    ('acceptance', _eq('ACCEPTANCE')),
    ('acceptance_note', _starts('ACCEPTANCE NOTE')),
    ('owner', _eq('OWNER')),
    ('review_due', _starts('NEXT REVIEW')),
]

LABELS = {
    'ref': 'Entry ID', 'assessment': 'Assessment area', 'position': 'Row order', 'source_ref': 'Ref (source)',
    'activity': 'Location / activity', 'hazard': 'Hazard', 'hazardous_event': 'Hazardous event / exposure',
    'causes': 'Causes / triggers', 'consequences': 'Consequences', 'persons_exposed': 'Persons exposed',
    'initial_probability': 'Initial probability', 'initial_effect': 'Initial effect',
    'preventive_controls': 'Preventive controls', 'protective_controls': 'Protective controls',
    'residual_probability': 'Residual probability', 'residual_effect': 'Residual effect',
    'severity_basis': 'Severity basis', 'further_controls': 'Further controls / action',
    'responsible_function': 'Responsible function', 'review_status': 'Review status', 'acceptance': 'Acceptance',
    'acceptance_note': 'Acceptance note', 'owner': 'Owner', 'review_due': 'Next review',
}


def _header(ws):
    for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 20), values_only=True), start=1):
        headers = [norm(v) for v in row]
        if 'HAZARD' in headers and any(h.startswith('INITIAL PROBABILITY') for h in headers):
            return r_idx, headers
    return None, []


def is_hira(wb) -> bool:
    return any(_header(ws)[0] for ws in wb.worksheets)


def area_title(sheet_title: str) -> str:
    return re.sub(r'^\s*OH\s*&\s*S\s+', '', sheet_title, flags=re.I).strip() or sheet_title


def read(wb) -> tuple[list[dict], dict]:
    """Rows and metadata of every assessment sheet."""
    rows, meta = [], {'assessments': [], 'document_number': 'GPS HIRA', 'revision': ''}
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 15), values_only=True):
            for value in row:
                if m := re.search(r'\bRev\s*(\d{1,3})\b', _cell_text(value)):
                    meta['revision'] = meta['revision'] or m.group(1)
        header_row, headers = _header(ws)
        if header_row is None:
            continue
        mapping, used = {}, set()
        for idx, header in enumerate(headers):
            for fld, test in COLUMNS:
                if header and fld not in used and test(header):
                    mapping[idx] = fld
                    used.add(fld)
                    break
        note = next((_cell_text(r[0]) for r in ws.iter_rows(min_row=2, max_row=header_row - 1, values_only=True)
                     if r and _cell_text(r[0]) and len(_cell_text(r[0])) > 40), '')
        title = area_title(ws.title)
        meta['assessments'].append({'title': title, 'sheet': ws.title, 'note': note})
        position = 0
        for r_idx, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
            values = {}
            for idx, fld in mapping.items():
                if fld.startswith('_'):
                    continue
                raw = row[idx] if idx < len(row) else None
                values[fld] = raw.date().isoformat() if isinstance(raw, datetime) else _cell_text(raw)
            if not any(values.get(f) for f in ('hazard', 'activity', 'hazardous_event')):
                continue
            position += 1
            rows.append({'sheet': ws.title, 'row': r_idx, 'ref': values.get('ref', '').upper(), 'assessment': title,
                         'position': position, 'values': values,
                         'errors': [] if values.get('hazard') else ['No hazard named in the Hazard column.']})
    return rows, meta


def _signature(assessment_id, activity, hazard, event) -> tuple:
    return (str(assessment_id), norm(activity), norm(hazard), norm(event))


def _convert(organization_id, values: dict, owners: dict) -> dict:
    data = {}
    for fld, text in values.items():
        if fld in ('initial_probability', 'initial_effect', 'residual_probability', 'residual_effect'):
            data[fld] = _score(text)
        elif fld == 'review_due':
            data[fld] = _date(text)
        elif fld == 'owner':
            data[fld] = _owner(organization_id, text, owners)
        elif fld == 'acceptance':
            data[fld] = _choice(text, Acceptance.choices, 'acceptance decision')
        elif fld != 'ref':
            data[fld] = text
    return data




def run(*, organization_id, rows: list, by, batch, meta: dict) -> dict:
    """Apply the rows (inside the caller's transaction); returns the per-row outcome."""
    areas, areas_added = {}, []
    for a in meta.get('assessments', []):
        area = HazardAssessment.objects.filter(organization_id=organization_id, title__iexact=a['title'],
                                               is_deleted=False).first()
        if area is None:
            area = save_assessment(organization_id=organization_id, by=by, data={'title': a['title'], 'note': a['note']})
            areas_added.append(f'{area.code} {area.title}')
        areas[a['title']] = area
    existing = list(live_hazards(organization_id).filter(assessment__in=areas.values()))
    by_ref = {h.ref: h for h in live_hazards(organization_id)}
    by_sig: dict[tuple, list[Hazard]] = {}
    for h in existing:
        by_sig.setdefault(_signature(h.assessment_id, h.activity, h.hazard, h.hazardous_event), []).append(h)
    owners, claimed, results = {}, set(), []
    for row in rows:
        values, area = row['values'], areas[row['assessment']]
        result = {'sheet': row['sheet'], 'row': row['row'], 'ref': row['ref'], 'file_ref': values.get('source_ref', ''),
                  'title': f"{values.get('activity', '')[:60]} · {values.get('hazard', '')[:70]}".strip(' ·'),
                  'status': 'error', 'changes': [], 'messages': list(row['errors'])}
        results.append(result)
        if row['errors']:
            continue
        if row['ref']:
            entry = by_ref.get(row['ref'])
            if entry is not None and entry.pk in claimed:
                result['messages'].append(f"{row['ref']} appears more than once in the file; only the first row is used.")
                continue
        else:
            candidates = [h for h in by_sig.get(_signature(area.id, values.get('activity', ''), values.get('hazard', ''),
                                                           values.get('hazardous_event', '')), []) if h.pk not in claimed]
            entry = candidates[0] if candidates else None
        try:
            with transaction.atomic():
                data = _convert(organization_id, values, owners)
                data.update(assessment=area, position=row['position'])
                if row['ref'] and entry is None:
                    data['ref'] = row['ref']
                before = _snapshot(entry) if entry else {}
                saved = save_hazard(organization_id=organization_id, data=data, by=by, hazard=entry, batch=batch,
                                    note=f'{batch.file_name}, {row["sheet"]} row {row["row"]}')
                after = _snapshot(saved)
                changed = [f for f in HAZARD_FIELDS if before.get(f) != after[f]
                           and (entry or after[f] not in (None, '', 0)) and f not in ('position', 'ref')]
                result['changes'] = [{'field': f, 'label': LABELS.get(f, f), 'before': before.get(f), 'after': after[f]}
                                     for f in changed]
                result['ref'] = saved.ref
                claimed.add(saved.pk)
                result['status'] = 'new' if entry is None else ('changed' if result['changes'] else 'unchanged')
        except (ContextServiceError, ValueError) as exc:
            result['messages'].append(str(exc))
    not_in_file = [h.ref for h in existing if h.pk not in claimed]
    counts = {s: sum(1 for r in results if r['status'] == s) for s in ('new', 'changed', 'unchanged', 'error')}
    return {'rows': results, 'counts': counts, 'unmatched_departments': [], 'departments_added': [],
            'sources_added': [f'Assessment area {a}' for a in areas_added], 'not_in_file': sorted(not_in_file)}
