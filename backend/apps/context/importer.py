"""
Import of the GPS register workbooks (GPS-HSF-410-001, -420-001, -610-001).

The workbook is read as GPS keeps it: each data sheet's header row is found by
its column names (not by cell position), section rows (STRENGTHS, THREATS …)
set the SWOT category, and note rows are skipped. Columns the app adds on
export (owner, review date …) are read when present.

An import is previewed first. The preview is a dry run: the rows are applied
inside a transaction that is rolled back, so it reports exactly what applying
would do, including rule failures. Rows are matched on their ref. Only columns
present in the file change; a row missing from the file is listed, never
deleted.
"""
import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime

import openpyxl
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .constants import (
    PARTY_PREFIX, EngagementPriority, Effectiveness, EntryStatus, ImportStatus, OpportunityDecision,
    OpportunityPriority, Register, Scope, Swot,
)
from .models import ContextIssue, ImportBatch, InterestedParty, RiskOrOpportunity
from .services import (
    FIELDS, ContextServiceError, RegisterService, _snapshot, live, record_quarter, require_manager,
    resolve_responsibility,
)

User = get_user_model()

MAX_IMPORT_BYTES = 10 * 1024 * 1024
XLSX_TYPES = {'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/octet-stream'}
REF_RE = re.compile(r'^[A-Z]{2,4}(-[A-Z])?-\d{1,4}$')


def norm(value) -> str:
    return re.sub(r'[^A-Z0-9&]+', ' ', str(value or '').upper()).strip()


# ── Column vocabularies ─────────────────────────────────────────────────────────
# (field, test on the normalized header). Order matters where a header repeats:
# in 610 the first Probability / Likely Effect pair is the current rating and the
# second the forecast after actions.

def _eq(*names):
    return lambda h: h in names


def _starts(prefix):
    return lambda h: h.startswith(prefix)


ISSUE_COLUMNS = [
    ('ref', _eq('REF NO')),
    ('recorded_on', _starts('DATE')),
    ('description', _eq('INTERNAL ISSUES', 'EXTERNAL ISSUES', 'ISSUES', 'ISSUE')),
    ('effect_on_ohsms', _starts('EFFECT ON OHSMS')),
    ('action', _eq('ACTION', 'ACTIONS')),
    ('expected_result', _starts('EXPECTED RESULT')),
    ('status', _starts('FINAL STATUS')),
    ('responsibility', _starts('RESPONSIBLE DEPARTMENT')),
    ('source_evidence', _starts('SOURCE')),
    ('affected_process', _starts('AFFECTED PROCESS')),
    ('owner', _eq('OWNER')),
    ('monitoring_method', _starts('MONITORING METHOD')),
    ('review_due', _starts('REVIEW DUE')),
]

PARTY_COLUMNS = [
    ('ref', _eq('REF NO')),
    ('name', _eq('INTERESTED PARTIES', 'INTERESTED PARTY')),
    ('needs_expectations', _starts('NEEDS & EXPECTATION')),
    ('related_issues', _starts('ISSUES RELATED')),
    ('risk_or_opportunity', _starts('POSSIBLE OH&S RISK')),
    ('legal_requirements', _starts('LEGAL REQUIREMENTS')),
    ('legal_verified', _starts('LEGAL VERIFIED')),
    ('other_requirements', _starts('OTHER REQUIREMENTS')),
    ('priority', _eq('PRIORITY')),
    ('source', _eq('SOURCE')),
    ('applicability', _starts('APPLICABILITY')),
    ('disposition', _starts('DISPOSITION')),
    ('owner', _eq('OWNER')),
    ('monitoring_method', _starts('MONITORING METHOD')),
    ('review_due', _starts('REVIEW DUE')),
]

RISK_COLUMNS = [
    ('ref', _eq('REF NO')),
    ('party_name', _eq('INTERESTED PARTY', 'INTERESTED PARTIES')),
    ('party_needs', _starts('NEEDS & EXPECTATION')),
    ('source_text', _eq('ISSUES', 'ISSUE', 'SOURCE')),
    ('risk', _eq('RISKS', 'RISK')),
    ('probability', _eq('PROBABILITY')),
    ('effect', _eq('LIKELY EFFECT')),
    ('_rating', _eq('RISK RATING')),
    ('risk_actions', _starts('ACTIONS TO ADDRESS RISK')),
    ('predicted_probability', _eq('PROBABILITY')),
    ('predicted_effect', _eq('LIKELY EFFECT')),
    ('_predicted_rating', _eq('RISK RATING')),
    ('opportunity', _eq('OPPORTUNITIES', 'OPPORTUNITY')),
    ('opportunity_actions', _starts('ACTIONS TO ACHIEVE OPPORTUNIT')),
    ('responsibility', _eq('RESPONSIBILITY')),
    ('last_reviewed', _starts('DATE LAST REVIEWED')),
    ('comments', _eq('COMMENTS')),
    ('performance_criteria', _starts('KEY PERFORMANCE CRITERIA')),
    ('expected_results', _starts('EXPECTED RESULTS')),
    ('q1', _eq('Q1')), ('q2', _eq('Q2')), ('q3', _eq('Q3')), ('q4', _eq('Q4')),
    ('evidence_reference', _starts('REFERENCED DOCUMENTED EVIDENCE')),
    ('ineffectiveness_action', _starts('REQUIRED ACTION FOR INEFFECTIVENESS')),
    ('opportunity_priority', _eq('OPPORTUNITY PRIORITY')),
    ('opportunity_decision', _eq('OPPORTUNITY DECISION')),
    ('decision_reason', _eq('DECISION REASON')),
    ('status', _eq('STATUS')),
    ('owner', _eq('OWNER')),
    ('monitoring_method', _starts('MONITORING METHOD')),
    ('review_due', _starts('REVIEW DUE')),
]

COLUMNS = {Register.ISSUES: ISSUE_COLUMNS, Register.PARTIES: PARTY_COLUMNS, Register.RISKS: RISK_COLUMNS}

LABELS = {
    'ref': 'Ref', 'recorded_on': 'Date', 'description': 'Issue', 'effect_on_ohsms': 'Effect on OHSMS',
    'action': 'Action', 'expected_result': 'Expected result', 'status': 'Status', 'lead_department': 'Lead department',
    'supporting_departments': 'Supporting departments', 'responsibility_note': 'Responsibility (unmatched)',
    'source_evidence': 'Source / evidence', 'affected_process': 'Affected process', 'owner': 'Owner',
    'monitoring_method': 'Monitoring method', 'review_due': 'Review due', 'swot': 'SWOT', 'scope': 'Internal/external',
    'name': 'Interested party', 'needs_expectations': 'Needs & expectations', 'related_issues': 'Related issues',
    'risk_or_opportunity': 'Possible risk or opportunity', 'legal_requirements': 'Legal requirements',
    'legal_verified': 'Legal verified', 'other_requirements': 'Other requirements', 'priority': 'Priority',
    'source': 'Source', 'applicability': 'Applicability', 'disposition': 'Disposition', 'risk': 'Risk',
    'probability': 'Probability', 'effect': 'Likely effect', 'risk_actions': 'Actions to address risk',
    'predicted_probability': 'Predicted probability', 'predicted_effect': 'Predicted effect',
    'opportunity': 'Opportunity', 'opportunity_actions': 'Actions to achieve opportunity',
    'opportunity_priority': 'Opportunity priority', 'opportunity_decision': 'Opportunity decision',
    'decision_reason': 'Decision reason', 'last_reviewed': 'Date last reviewed', 'comments': 'Comments',
    'performance_criteria': 'Key performance criteria', 'expected_results': 'Expected results',
    'evidence_reference': 'Evidence of review', 'ineffectiveness_action': 'Action for ineffectiveness',
    'source_issue': 'Source issue', 'source_party': 'Source party',
}

SECTIONS = {
    'STRENGTH': Swot.STRENGTH, 'WEAKNESS': Swot.WEAKNESS, 'OPPORTUNIT': Swot.OPPORTUNITY, 'THREAT': Swot.THREAT,
}


class ImportError_(ContextServiceError):
    """The file can't be read as a GPS register."""


# ── Reading ─────────────────────────────────────────────────────────────────────

@dataclass
class Parsed:
    register: str
    document_number: str = ''
    revision: str = ''
    rows: list = field(default_factory=list)
    sheets: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)


def _cell_text(value) -> str:
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _detect(headers: list[str]) -> str | None:
    hs = set(headers)
    if any(h.startswith('EFFECT ON OHSMS') for h in hs):
        return Register.ISSUES
    if 'RISKS' in hs and 'PROBABILITY' in hs:
        return Register.RISKS
    if any(h.startswith('NEEDS & EXPECTATION') for h in hs) and 'PRIORITY' in hs:
        return Register.PARTIES
    return None


def _map_columns(register, headers: list[str]) -> dict[int, str]:
    """Column index → field, consuming each field once so repeated headers map in order."""
    mapping, used = {}, set()
    for idx, header in enumerate(headers):
        if not header:
            continue
        for fld, test in COLUMNS[register]:
            if fld not in used and test(header):
                mapping[idx] = fld
                used.add(fld)
                break
    return mapping


def _sheet_scope(register: str, title: str, headers: list[str]) -> str | None:
    """Internal / external from the sheet; in the 610 workbook, 'party' for the interested-party sheet."""
    text = f'{title} {" ".join(headers)}'.upper()
    if register == Register.RISKS and 'INTERESTED PART' in title.upper():
        return 'party'
    if 'INTERNAL' in text:
        return Scope.INTERNAL
    if 'EXTERNAL' in text:
        return Scope.EXTERNAL
    return None


def read_workbook(file) -> Parsed:
    try:
        wb = openpyxl.load_workbook(file, data_only=True, read_only=False)
    except Exception:
        raise ImportError_('This file could not be opened as an Excel workbook (.xlsx).')
    from apps.risk_assessments import importer as hira  # the HIRA workbook has its own layout
    if hira.is_hira(wb):
        rows, meta = hira.read(wb)
        return Parsed(register=Register.HIRA, document_number=meta['document_number'], revision=meta['revision'],
                      rows=rows, sheets=[a['sheet'] for a in meta['assessments']], meta=meta)
    from apps.legal import importer as legal  # and so has the legal register workbook
    if legal.is_legal(wb):
        rows, meta = legal.read(wb)
        return Parsed(register=Register.LEGAL, document_number=meta['document_number'], revision=meta['revision'],
                      rows=rows, sheets=[t['sheet'] for t in meta['tables']], meta=meta)
    from apps.objectives import importer as objectives  # and the yearly objectives workbooks
    if objectives.is_objectives(wb):
        rows, meta = objectives.read(wb)
        return Parsed(register=Register.OBJECTIVES, document_number=meta['document_number'], revision=meta['revision'],
                      rows=rows, sheets=meta['sheets'], meta=meta)
    found: Parsed | None = None
    doc_numbers, revisions = [], []
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 40), values_only=True):
            for value in row:
                text = _cell_text(value)
                if m := re.search(r'\b(GPS-[A-Z]{2,5}-\d{3}-\d{3}|HSEF-\d{3}-\d{3})\b', text):
                    doc_numbers.append(m.group(1))
                if m := re.search(r'\bRevision:?\s*(\d{1,3})\b', text, re.I):
                    revisions.append(m.group(1))
        header_row, headers = None, []
        for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 30), values_only=True), start=1):
            normalized = [norm(v) for v in row]
            if 'REF NO' in normalized:
                header_row, headers = r_idx, normalized
                break
        if header_row is None:
            continue
        register = _detect(headers)
        if register is None:
            continue
        if found is None:
            found = Parsed(register=register)
        elif found.register != register:
            raise ImportError_('The workbook mixes registers; import one register per file.')
        found.sheets.append(ws.title)
        _read_sheet(found, ws, header_row, headers)
    if found is None:
        raise ImportError_("No register sheet found. Each data sheet needs a header row with 'REF NO.' "
                           'and the GPS column names.')
    from .control import read_cover
    found.meta['control'] = {k: v.isoformat() if isinstance(v, date) else v for k, v in read_cover(wb).items()}
    gps_numbers = [d for d in doc_numbers if d.startswith('GPS-')]
    found.document_number = (gps_numbers or doc_numbers or [''])[0]
    found.revision = revisions[0] if revisions else ''
    return found


def _read_sheet(parsed: Parsed, ws, header_row: int, headers: list[str]) -> None:
    mapping = _map_columns(parsed.register, headers)
    ref_col = next(i for i, f in mapping.items() if f == 'ref')
    scope = _sheet_scope(parsed.register, ws.title, headers)
    swot = ''
    for r_idx, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
        cells = [_cell_text(v) for v in row]
        filled = [c for c in cells if c]
        if not filled:
            continue
        ref = cells[ref_col].upper() if ref_col < len(cells) else ''
        if not REF_RE.match(ref):
            section = next((s for key, s in SECTIONS.items() if key in norm(ref)), None) if ref else None
            if section and len(filled) == 1:
                swot = section
            elif ref and len(filled) == 1 and norm(ref) in ('NOT CLASSIFIED', 'OTHER'):
                swot = ''
            elif len(filled) > 1 and not filled[0].upper().startswith('NOTE'):
                parsed.rows.append({'sheet': ws.title, 'row': r_idx, 'ref': ref, 'scope': scope, 'swot': swot,
                                    'values': {}, 'errors': ['No ref in the REF NO. column.']})
            continue
        values = {}
        for idx, fld in mapping.items():
            if fld.startswith('_'):
                continue
            raw = row[idx] if idx < len(row) else None
            values[fld] = raw.date().isoformat() if isinstance(raw, datetime) else \
                raw.isoformat() if isinstance(raw, date) else _cell_text(raw)
        parsed.rows.append({'sheet': ws.title, 'row': r_idx, 'ref': ref, 'scope': scope, 'swot': swot,
                            'values': values, 'errors': []})


# ── Converting cell text to model values ────────────────────────────────────────

def _date(text: str):
    if not text:
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d.%m.%Y', '%d-%m-%Y', '%d %b %Y', '%d %B %Y'):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"'{text}' is not a date (use DD/MM/YYYY)")


def _score(text: str):
    if not text:
        return None
    try:
        value = int(float(text))
    except ValueError:
        raise ValueError(f"'{text}' is not a number from 1 to 5")
    if not 1 <= value <= 5:
        raise ValueError(f'{value} is outside 1–5')
    return value


def _choice(text: str, choices, what: str):
    if not text:
        return ''
    key = norm(text)
    aliases = {'N A': 'NA', 'NOT APPLICABLE': 'NA', 'PARTLY EFFECTIVE': 'PARTIALLY EFFECTIVE'}
    key = aliases.get(key, key)
    for value, label in choices:
        if key in (norm(value), norm(label)):
            return value
    raise ValueError(f"'{text}' is not a valid {what} ({', '.join(label for _, label in choices)})")


def _yes_no(text: str):
    if not text:
        return False
    if norm(text) in ('YES', 'Y', 'TRUE', 'VERIFIED'):
        return True
    if norm(text) in ('NO', 'N', 'FALSE'):
        return False
    raise ValueError(f"'{text}' should be Yes or No")


def _owner(organization_id, text: str, cache: dict):
    if not text:
        return None
    key = text.strip().lower()
    if key not in cache:
        users = User.objects.filter(organization_id=organization_id, is_active=True)
        cache[key] = next((u for u in users if key in (u.email.lower(), u.full_name.lower())), False)
    if cache[key] is False:
        raise ValueError(f"Owner '{text}' is not a member of this organization")
    return cache[key]


CONVERT = {
    'recorded_on': _date, 'review_due': _date, 'last_reviewed': _date,
    'probability': _score, 'effect': _score, 'predicted_probability': _score, 'predicted_effect': _score,
    'legal_verified': _yes_no,
    'status': lambda t: _choice(t, EntryStatus.choices, 'status') or EntryStatus.OPEN,
    'priority': lambda t: _choice(t, EngagementPriority.choices, 'priority'),
    'opportunity_priority': lambda t: _choice(t, OpportunityPriority.choices, 'opportunity priority'),
    'opportunity_decision': lambda t: _choice(t, OpportunityDecision.choices, 'opportunity decision'),
}


# ── Planning and applying ───────────────────────────────────────────────────────

class _DryRun(Exception):
    def __init__(self, plan):
        self.plan = plan


def _same_name(a: str, b: str) -> bool:
    return norm(a) == norm(b)


def _party_refs(organization_id, rows) -> dict[int, tuple[str, str]]:
    """
    420 rows may carry INT-/EXT- refs; parties use IP-I-/IP-E-. Map each by name
    to an existing party, else keep the number if free, else take the next free ref.
    Returns row index → (ref, reason).
    """
    existing = list(InterestedParty.objects.filter(organization_id=organization_id))
    taken = {p.ref for p in existing}
    claimed, result = set(), {}
    for i, row in enumerate(rows):
        ref = row['ref']
        if ref.startswith('IP-') or row['errors']:
            claimed.add(ref)
            continue
        scope = row['scope'] if row['scope'] in Scope.values else Scope.EXTERNAL
        prefix = PARTY_PREFIX[scope]
        name = row['values'].get('name', '')
        match = next((p for p in existing if not p.is_deleted and p.scope == scope and _same_name(p.name, name)), None)
        if match and match.ref not in claimed:
            result[i] = (match.ref, f'{ref} → {match.ref} (same party name)')
        else:
            number = re.search(r'(\d+)$', ref).group(1)
            candidate = f'{prefix}-{int(number):02d}'
            if candidate in taken or candidate in claimed:
                candidate = _next_free(prefix, taken | claimed)
                result[i] = (candidate, f'{ref} → {candidate} (new party; {prefix}-{int(number):02d} is taken)')
            else:
                result[i] = (candidate, f'{ref} → {candidate} (new party)')
        claimed.add(result[i][0])
    return result


def _next_free(prefix: str, used: set) -> str:
    n = 1
    while f'{prefix}-{n:02d}' in used:
        n += 1
    return f'{prefix}-{n:02d}'


def _display(value):
    if isinstance(value, list):
        return ', '.join(value)
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    return value


def _run(*, organization_id, rows: list, by, batch: ImportBatch, register: str, year: int,
         create_departments: bool, meta: dict | None = None) -> dict:
    """Apply the rows; returns the per-row outcome. Called inside a transaction."""
    model = {Register.ISSUES: ContextIssue, Register.PARTIES: InterestedParty, Register.RISKS: RiskOrOpportunity}[register]
    owners: dict = {}
    party_refs = _party_refs(organization_id, rows) if register == Register.PARTIES else {}
    seen, results, unmatched, sources_added, departments_added = set(), [], set(), [], set()
    for i, row in enumerate(rows):
        values = row['values']
        ref, mapping_note = party_refs.get(i, (row['ref'], ''))
        result = {'sheet': row['sheet'], 'row': row['row'], 'ref': ref, 'file_ref': row['ref'],
                  'title': (values.get('description') or values.get('name') or values.get('risk')
                            or values.get('opportunity') or values.get('party_name') or '')[:140],
                  'status': 'error', 'changes': [], 'messages': list(row['errors'])}
        if mapping_note:
            result['messages'].append(mapping_note)
        results.append(result)
        if row['errors']:
            continue
        if ref in seen:
            result['messages'].append(f'{ref} appears more than once in the file; only the first row is used.')
            continue
        seen.add(ref)
        try:
            with transaction.atomic():
                data = _convert(organization_id, model, row, values, owners, create_departments, unmatched,
                                departments_added)
                data['ref'] = ref
                entry = live(model, organization_id).filter(ref=ref).first()
                if model is RiskOrOpportunity:
                    _link_source(organization_id, row, values, entry, data, by, batch, result, sources_added)
                quarters = {q: data.pop(f'q{q}') for q in (1, 2, 3, 4) if f'q{q}' in data}
                before = _snapshot(entry, FIELDS[model]) if entry else {}
                saved = RegisterService.save(model, organization_id=organization_id, data=dict(data), by=by,
                                             entry=entry, batch=batch, note=f'{batch.file_name}, row {row["row"]}')
                after = _snapshot(saved, FIELDS[model])
                changed = [f for f in FIELDS[model] if before.get(f) != after[f] and (entry or after[f] not in (None, '', [], False))]
                result['changes'] = [{'field': f, 'label': LABELS.get(f, f), 'before': _display(before.get(f)),
                                      'after': _display(after[f])} for f in changed if f != 'ref' or entry]
                for q, rating in quarters.items():
                    if not rating:
                        continue
                    current = saved.quarterly_reviews.filter(year=year, quarter=q).first()
                    if current is None or current.rating != rating:
                        record_quarter(entry=saved, year=year, quarter=q, rating=rating, evidence='',
                                       reviewed_on=None, by=by, batch=batch)
                        result['changes'].append({'field': f'q{q}', 'label': f'Q{q} {year}',
                                                  'before': current.get_rating_display() if current else None,
                                                  'after': Effectiveness(rating).label})
                result['status'] = 'new' if entry is None else ('changed' if result['changes'] else 'unchanged')
        except (ContextServiceError, ValueError) as exc:
            result['status'] = 'error'
            result['messages'].append(str(exc))
    control = None
    if (meta or {}).get('control'):
        from .control import from_import
        try:
            with transaction.atomic():
                control = from_import(organization_id=organization_id, register=register, cover=meta['control'],
                                      document_number=batch.document_number, by=by, batch=batch)
        except ContextServiceError as exc:
            control = {'sheet': 'Cover Page', 'row': 0, 'ref': batch.document_number, 'file_ref': '',
                       'title': 'Document control', 'status': 'error', 'changes': [], 'messages': [str(exc)]}
    not_in_file = list(live(model, organization_id).exclude(ref__in=seen).order_by('ref').values_list('ref', flat=True))
    counts = {s: sum(1 for r in results if r['status'] == s) for s in ('new', 'changed', 'unchanged', 'error')}
    return {'rows': results, 'counts': counts, 'unmatched_departments': sorted(unmatched),
            'departments_added': sorted(departments_added),
            'sources_added': sources_added, 'not_in_file': not_in_file, 'control': control}


def _convert(organization_id, model, row, values: dict, owners: dict, create_departments: bool, unmatched: set,
             departments_added: set) -> dict:
    data = {}
    for fld, text in values.items():
        if fld in ('ref', 'party_name', 'party_needs', 'source_text', 'responsibility'):
            continue
        if fld in ('q1', 'q2', 'q3', 'q4'):
            data[fld] = _choice(text, Effectiveness.choices, 'effectiveness rating')
            continue
        if fld == 'owner':
            data['owner'] = _owner(organization_id, text, owners)
            continue
        convert = CONVERT.get(fld)
        data[fld] = convert(text) if convert else text
    if 'responsibility' in values:
        lead, supporting, names = resolve_responsibility(organization_id, values['responsibility'], create_departments,
                                                         departments_added)
        unmatched.update(n.replace(' (Lead)', '') for n in names)
        data.update(lead_department=lead, supporting_departments=supporting, responsibility_note='; '.join(names))
    if model is ContextIssue:
        if row['scope'] not in Scope.values:
            raise ValueError("Can't tell from the sheet whether these issues are internal or external.")
        data['scope'] = row['scope']
        data['swot'] = row['swot']
    elif model is InterestedParty:
        data['scope'] = row['scope'] if row['scope'] in Scope.values else (
            Scope.INTERNAL if row['ref'].startswith(('INT', 'IP-I')) else Scope.EXTERNAL)
    return data


def _link_source(organization_id, row, values, entry, data, by, batch, result, sources_added):
    """A 610 row belongs to the issue or party with the same ref; add the source if the register lacks it."""
    ref = data['ref']
    if row['scope'] == 'party' or ref.startswith('IP-'):
        party = live(InterestedParty, organization_id).filter(ref=ref).first()
        name = values.get('party_name', '')
        if party is None:
            if not name:
                raise ValueError(f'No interested party {ref} in the register, and the row does not name one.')
            party = RegisterService.save(InterestedParty, organization_id=organization_id, by=by, batch=batch, data={
                'ref': ref, 'scope': Scope.INTERNAL if ref.startswith('IP-I') else Scope.EXTERNAL, 'name': name,
                'needs_expectations': values.get('party_needs', ''), 'related_issues': values.get('source_text', ''),
            }, note=f'Added from {batch.file_name}, row {row["row"]}')
            sources_added.append(f'{ref} {name[:80]}')
            result['messages'].append(f'Adds interested party {ref} to the 4.2 register.')
        elif name and not _same_name(party.name, name):
            # Linking would attach this risk to the wrong party; the refs need fixing first.
            raise ValueError(f'{ref} is "{party.name[:70]}" in the 4.2 register but "{name[:70]}" in this file. '
                             'Correct the ref in one of them (import 610 before 420 so 420 rows match by name).')
        data['source_party'], data['source_issue'] = party, None
    elif row['scope'] in Scope.values:
        issue = live(ContextIssue, organization_id).filter(ref=ref).first()
        if issue is None:
            text = values.get('source_text', '')
            if not text:
                raise ValueError(f'No issue {ref} in the 4.1 register, and the row does not describe one.')
            issue = RegisterService.save(ContextIssue, organization_id=organization_id, by=by, batch=batch, data={
                'ref': ref, 'scope': row['scope'], 'description': text,
            }, note=f'Added from {batch.file_name}, row {row["row"]}')
            sources_added.append(f'{ref} {text[:80]}')
            result['messages'].append(f'Adds issue {ref} to the 4.1 register.')
        data['source_issue'], data['source_party'] = issue, None
    else:
        data['source_issue'] = data['source_party'] = None


# ── Public API ──────────────────────────────────────────────────────────────────

def upload(*, organization_id, file, by, year: int | None = None, create_departments: bool = False) -> ImportBatch:
    """Store the file and preview what importing it would change."""
    require_manager(by)
    if file.size > MAX_IMPORT_BYTES:
        raise ImportError_('The workbook must be 10 MB or smaller.')
    if not (file.name or '').lower().endswith('.xlsx'):
        raise ImportError_('Upload the register as an Excel workbook (.xlsx).')
    digest = hashlib.sha256()
    for chunk in file.chunks():
        digest.update(chunk)
    file.seek(0)
    parsed = read_workbook(file)
    file.seek(0)
    if not parsed.revision and (m := re.search(r'Rev\.?\s*(\d{1,3})', file.name or '', re.I)):
        parsed.revision = m.group(1)
    batch = ImportBatch(organization_id=organization_id, register=parsed.register, file_name=file.name[:255],
                        sha256=digest.hexdigest(), document_number=parsed.document_number,
                        revision=parsed.revision, rows=parsed.rows, uploaded_by=by,
                        preview={'year': year or timezone.localdate().year, 'sheets': parsed.sheets,
                                 'create_departments': create_departments, 'meta': parsed.meta})
    batch.file.save(file.name, file, save=False)
    batch.save()
    return preview(batch, by=by)


def preview(batch: ImportBatch, *, by, create_departments: bool | None = None) -> ImportBatch:
    require_manager(by)
    if batch.status != ImportStatus.PREVIEWED:
        raise ContextServiceError('This import has already been applied or discarded.')
    if create_departments is not None:
        batch.preview['create_departments'] = create_departments
    settings_ = {k: batch.preview[k] for k in ('year', 'sheets', 'create_departments', 'meta') if k in batch.preview}
    try:
        with transaction.atomic():
            raise _DryRun(_execute(batch, by, settings_))
    except _DryRun as dry:
        plan = dry.plan
    batch.preview = {**settings_, **plan}
    batch.save(update_fields=['preview'])
    return batch


@transaction.atomic
def apply(batch: ImportBatch, *, by) -> ImportBatch:
    require_manager(by)
    batch = ImportBatch.objects.select_for_update().get(pk=batch.pk)
    if batch.status != ImportStatus.PREVIEWED:
        raise ContextServiceError('This import has already been applied or discarded.')
    result = _execute(batch, by, batch.preview)
    batch.status, batch.applied_by, batch.applied_at, batch.result = ImportStatus.APPLIED, by, timezone.now(), result
    batch.save()
    return batch


def _execute(batch: ImportBatch, by, settings_: dict) -> dict:
    if batch.register == Register.HIRA:
        from apps.risk_assessments import importer as hira
        return hira.run(organization_id=batch.organization_id, rows=batch.rows, by=by, batch=batch,
                        meta=settings_.get('meta') or {})
    if batch.register == Register.LEGAL:
        from apps.legal import importer as legal
        return legal.run(organization_id=batch.organization_id, rows=batch.rows, by=by, batch=batch,
                         meta=settings_.get('meta') or {})
    if batch.register == Register.OBJECTIVES:
        from apps.objectives import importer as objectives
        return objectives.run(organization_id=batch.organization_id, rows=batch.rows, by=by, batch=batch,
                              meta=settings_.get('meta') or {})
    return _run(organization_id=batch.organization_id, rows=batch.rows, by=by, batch=batch, register=batch.register,
                year=settings_['year'], create_departments=settings_['create_departments'],
                meta=settings_.get('meta'))


def discard(batch: ImportBatch, *, by) -> ImportBatch:
    require_manager(by)
    if batch.status != ImportStatus.PREVIEWED:
        raise ContextServiceError('Only an import that has not been applied can be discarded.')
    batch.status = ImportStatus.DISCARDED
    batch.save(update_fields=['status'])
    return batch

