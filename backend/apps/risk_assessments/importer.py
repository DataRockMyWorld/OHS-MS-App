"""
Import of the GPS HIRA workbook through the same upload → dry-run preview →
apply flow as the context registers. Two layouts are read:

- the approved consolidated register GPS-HSF-612-001: activity tabs
  "A - Field & Station" … "G - Contractors" (code A, title Field & Station),
  one row per master ID (GPS-HIRA-001 …), plus the cover (document control)
  and the VALIDATION ACTIONS sheet;
- the earlier Operations Rev02 workbook: one sheet per area (OH&S Head Office
  …), rows matched on ENTRY ID or on area + activity + hazard + event.

A master ID not yet in the app is first looked for among the entries still
under their Rev02 IDs (same source reference, activity, hazard and event; or
the only one with the same source reference and activity): that entry takes
the master ID and keeps its old ID as previous_ref, with its history,
verification, acceptance and actions. The START HERE, matrix and PROCESS &
SOURCE MAP sheets are derived and skipped. Nothing is deleted.
"""
import re
from datetime import datetime

from django.db import transaction

from apps.context.importer import _cell_text, _choice, _date, _eq, _owner, _score, _starts, norm
from apps.context.services import ContextServiceError
from .constants import MASTER_PREFIX, Acceptance, ValidationStatus
from .models import Hazard, HazardAssessment, ValidationAction
from .services import (
    HAZARD_FIELDS, VALIDATION_FIELDS, _snapshot, _validation_snapshot, live_hazards, save_assessment, save_hazard,
    save_validation,
)

def _any(*tests):
    return lambda h: any(t(h) for t in tests)


COLUMNS = [
    ('ref', _any(_eq('ENTRY ID'), _eq('MASTER ID'))),
    ('previous_ref', _eq('PREVIOUS ID')),
    ('category', _eq('CATEGORY')),
    ('source_area', _eq('SOURCE AREA')),
    ('source_ref', _any(_eq('SOURCE REFERENCE'), _starts('REF'))),
    ('activity', _any(_starts('LOCATION'), _starts('ACTIVITY'))),
    ('hazard', _eq('HAZARD')),
    ('hazardous_event', _any(_starts('HAZARDOUS EVENT'), _starts('EVENT'))),
    ('causes', _starts('CAUSES')),
    ('consequences', lambda h: h.startswith('HUMAN') or h.startswith('CONSEQUENCE')),
    ('persons_exposed', _starts('PERSONS')),
    ('initial_probability', _any(_starts('INITIAL PROBABILITY'), _eq('INITIAL P'))),
    ('initial_effect', _any(_starts('INITIAL EFFECT'), _eq('INITIAL E'))),
    ('_initial_rating', _starts('INITIAL RATING')),
    ('preventive_controls', _starts('EXISTING PREVENTIVE')),
    ('protective_controls', _starts('EXISTING PROTECTIVE')),
    ('residual_probability', _any(_starts('RESIDUAL PROBABILITY'), _starts('CURRENT OR FORECAST RESIDUAL'))),
    ('residual_effect', _any(_starts('RESIDUAL EFFECT'), _eq('RESIDUAL E'))),
    ('_residual_rating', _starts('RESIDUAL RATING')),
    ('_band', _eq('RISK BAND')),
    ('further_controls', _any(_starts('FURTHER CONTROLS'), _starts('ADDITIONAL CONTROLS'))),
    ('responsible_function', _any(_starts('RESPONSIBLE FUNCTION'), _eq('ACTION OWNER'))),
    ('review_status', _any(_starts('REVIEW STATUS'), _starts('STATUS'))),
    ('original_source', _eq('ORIGINAL SOURCE')),
    ('severity_basis', _starts('SEVERITY BASIS')),
    ('acceptance', _eq('ACCEPTANCE')),
    ('acceptance_note', _starts('ACCEPTANCE NOTE')),
    ('owner', _eq('OWNER')),
    ('review_due', _starts('NEXT REVIEW')),
]

VALIDATION_COLUMNS = [
    ('number', _eq('')), ('area', _eq('AREA')), ('action', _starts('REQUIRED ACTION')), ('owner', _eq('OWNER')),
    ('status', _eq('STATUS')), ('note', _starts('VERIFICATION NOTE')),
]
VALIDATION_LABELS = {'number': '#', 'area': 'Area', 'action': 'Required action', 'owner': 'Owner',
                     'status': 'Status', 'note': 'Verification note'}

LABELS = {
    'ref': 'Master ID', 'previous_ref': 'Previous ID', 'assessment': 'Activity tab', 'position': 'Row order',
    'category': 'Category', 'source_area': 'Source area', 'source_ref': 'Source reference',
    'original_source': 'Original source',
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
        if 'HAZARD' in headers and any(h.startswith('INITIAL PROBABILITY') or h == 'INITIAL P' for h in headers):
            return r_idx, headers
    return None, []


def is_hira(wb) -> bool:
    return any(_header(ws)[0] for ws in wb.worksheets)


def area_title(sheet_title: str) -> str:
    return re.sub(r'^\s*OH\s*&\s*S\s+', '', sheet_title, flags=re.I).strip() or sheet_title


def area_of(sheet_title: str) -> tuple[str, str]:
    """(code, title): "A - Field & Station" → ("A", "Field & Station"); Rev02 sheets get their code later."""
    if m := re.match(r'^\s*([A-Z]{1,8})\s+-\s+(.+?)\s*$', sheet_title):
        return m.group(1), m.group(2)
    return '', area_title(sheet_title)


def _validation(wb) -> list[dict]:
    """The VALIDATION ACTIONS sheet: #, area, required action, owner, status, verification note."""
    for ws in wb.worksheets:
        for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 10), values_only=True), start=1):
            headers = [norm(v) for v in row]
            if not any(h.startswith('REQUIRED ACTION') for h in headers):
                continue
            mapping = {}
            for idx, header in enumerate(headers):
                for fld, test in VALIDATION_COLUMNS:
                    if fld not in mapping.values() and (test(header) if fld != 'number' else idx == 0):
                        mapping[idx] = fld
                        break
            out = []
            for n, values in enumerate(ws.iter_rows(min_row=r_idx + 1, values_only=True), start=r_idx + 1):
                v = {fld: _cell_text(values[idx]) if idx < len(values) else '' for idx, fld in mapping.items()}
                if not v.get('action'):
                    continue
                number = v.get('number', '')
                v['number'] = f'{int(float(number)):02d}' if re.fullmatch(r'\d+(\.0)?', number) else number
                out.append({'sheet': ws.title, 'row': n, 'values': v})
            return out
    return []


def read(wb) -> tuple[list[dict], dict]:
    """Rows and metadata of every assessment sheet."""
    from apps.context.control import read_cover
    cover = read_cover(wb)
    rows, meta = [], {'assessments': [], 'document_number': cover.get('document_number') or 'GPS HIRA',
                      'revision': cover.get('revision', ''), 'validation': _validation(wb)}
    if cover.get('document_number'):
        meta['control'] = {k: v.isoformat() if hasattr(v, 'isoformat') else v for k, v in cover.items()}
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 15), values_only=True):
            for value in row:
                if not cover.get('revision') and (m := re.search(r'\bRev\s*(\d{1,3})\b', _cell_text(value))):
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
        code, title = area_of(ws.title)
        meta['assessments'].append({'code': code, 'title': title, 'sheet': ws.title, 'note': note})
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




def _legacy_match(row_values: dict, legacy: list[Hazard], claimed: set) -> Hazard | None:
    """A Rev02 entry (HO-/PW-/FW- ID) that a master-ID row continues."""
    free = [h for h in legacy if h.pk not in claimed]
    key = (norm(row_values.get('source_ref')), norm(row_values.get('activity')))
    exact = [h for h in free if (norm(h.source_ref), norm(h.activity)) == key
             and (norm(h.hazard), norm(h.hazardous_event)) ==
             (norm(row_values.get('hazard')), norm(row_values.get('hazardous_event')))]
    if exact:
        return exact[0]
    # The consolidated register merged a few rows (e.g. two hazards of one task): the only candidate.
    same_task = [h for h in free if (norm(h.source_ref), norm(h.activity)) == key and key[1]]
    return same_task[0] if len(same_task) == 1 else None


def _areas(organization_id, meta: dict, by) -> tuple[dict, list]:
    areas, added = {}, []
    for a in meta.get('assessments', []):
        found = HazardAssessment.objects.filter(organization_id=organization_id, is_deleted=False)
        area = (found.filter(code=a['code']).first() if a.get('code') else None) \
            or found.filter(title__iexact=a['title']).first()
        if area is None:
            data = {'title': a['title'], 'note': a['note']}
            if a.get('code'):
                data['code'] = a['code']
            area = save_assessment(organization_id=organization_id, by=by, data=data)
            added.append(f'{area.code} {area.title}')
        elif a.get('code') and (area.title != a['title'] or (a['note'] and area.note != a['note'])):
            area = save_assessment(organization_id=organization_id, by=by, assessment=area,
                                   data={'title': a['title'], 'note': a['note'] or area.note})
        areas[a['title']] = area
    return areas, added


def _run_validation(organization_id, items: list, by, batch) -> list[dict]:
    results = []
    existing = {v.number: v for v in ValidationAction.objects.filter(organization_id=organization_id)}
    for item in items:
        v = dict(item['values'])
        status_text = norm(v.get('status'))
        v['status'] = next((code for code, label in ValidationStatus.choices if norm(label) == status_text
                            or norm(code) == status_text), ValidationStatus.PENDING)
        entry = existing.get(v.get('number', ''))
        result = {'sheet': item['sheet'], 'row': item['row'], 'ref': f"Validation {v.get('number', '')}".strip(),
                  'file_ref': '', 'title': v.get('action', '')[:120], 'status': 'error', 'changes': [], 'messages': []}
        results.append(result)
        try:
            with transaction.atomic():
                before = _validation_snapshot(entry) if entry else {}
                saved = save_validation(organization_id=organization_id, data={f: v.get(f, '') for f in VALIDATION_FIELDS},
                                        by=by, action=entry, batch=batch,
                                        note=f'{batch.file_name}, {item["sheet"]} row {item["row"]}')
                after = _validation_snapshot(saved)
                result['changes'] = [{'field': f, 'label': VALIDATION_LABELS[f], 'before': before.get(f), 'after': after[f]}
                                     for f in VALIDATION_FIELDS if entry and before.get(f) != after[f]]
                result['status'] = 'new' if entry is None else ('changed' if result['changes'] else 'unchanged')
        except ContextServiceError as exc:
            result['messages'].append(str(exc))
    return results


def run(*, organization_id, rows: list, by, batch, meta: dict) -> dict:
    """Apply the rows (inside the caller's transaction); returns the per-row outcome."""
    areas, areas_added = _areas(organization_id, meta, by)
    existing = list(live_hazards(organization_id).select_related('assessment'))
    by_ref = {h.ref: h for h in existing}
    legacy = [h for h in existing if not h.ref.startswith(f'{MASTER_PREFIX}-')]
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
        carried, old_ref = None, ''
        if row['ref']:
            entry = by_ref.get(row['ref'])
            if entry is not None and entry.pk in claimed:
                result['messages'].append(f"{row['ref']} appears more than once in the file; only the first row is used.")
                continue
            if entry is None and row['ref'].startswith(f'{MASTER_PREFIX}-'):
                entry = carried = _legacy_match(values, legacy, claimed)
                old_ref = carried.ref if carried else ''
        else:
            candidates = [h for h in by_sig.get(_signature(area.id, values.get('activity', ''), values.get('hazard', ''),
                                                           values.get('hazardous_event', '')), []) if h.pk not in claimed]
            entry = candidates[0] if candidates else None
        try:
            with transaction.atomic():
                data = _convert(organization_id, values, owners)
                data.update(assessment=area, position=row['position'])
                if row['ref'] and (entry is None or carried):
                    data['ref'] = row['ref']
                if carried and not carried.previous_ref:
                    data['previous_ref'] = old_ref
                before = _snapshot(entry) if entry else {}
                saved = save_hazard(organization_id=organization_id, data=data, by=by, hazard=entry, batch=batch,
                                    note=f'{batch.file_name}, {row["sheet"]} row {row["row"]}')
                after = _snapshot(saved)
                changed = [f for f in HAZARD_FIELDS if before.get(f) != after[f]
                           and (entry or after[f] not in (None, '', 0)) and f not in ('position', 'ref')]
                result['changes'] = [{'field': f, 'label': LABELS.get(f, f), 'before': before.get(f), 'after': after[f]}
                                     for f in changed]
                if carried:
                    result['messages'].append(f'{old_ref} becomes {saved.ref}; its history, verification and '
                                              'actions stay with it.')
                result['ref'] = saved.ref
                claimed.add(saved.pk)
                result['status'] = 'new' if entry is None else ('changed' if result['changes'] else 'unchanged')
        except (ContextServiceError, ValueError) as exc:
            result['messages'].append(str(exc))
    not_in_file = [h.ref for h in existing if h.pk not in claimed]
    counts = {s: sum(1 for r in results if r['status'] == s) for s in ('new', 'changed', 'unchanged', 'error')}
    control = None
    if meta.get('control'):
        from apps.context.control import from_import
        try:
            with transaction.atomic():
                control = from_import(organization_id=organization_id, register='hira', cover=meta['control'],
                                      document_number=batch.document_number, by=by, batch=batch)
        except ContextServiceError as exc:
            control = {'sheet': 'Cover Page', 'row': 0, 'ref': batch.document_number, 'file_ref': '',
                       'title': 'Document control', 'status': 'error', 'changes': [], 'messages': [str(exc)]}
    return {'rows': results, 'counts': counts, 'unmatched_departments': [], 'departments_added': [],
            'sources_added': [f'Activity tab {a}' for a in areas_added], 'not_in_file': sorted(not_in_file),
            'control': control, 'validation': _run_validation(organization_id, meta.get('validation', []), by, batch)}
