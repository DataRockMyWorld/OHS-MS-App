"""
Import of the GPS legal and other requirements workbook (Rebuilt Rev00 layout),
through the context registers' upload → dry-run preview → apply flow.

Each sheet is recognised by its header row: 04 Legal Sources (Source ID), 03
Compliance Register (Obligation ID), 05 Other Requirements (Other Req ID), 06
Renewals & Permits (Renewal ID), 08 Applicability Review (Decision ID) and 07
Actions & Gaps (Action ID). Rows match on their IDs; only columns present
change; nothing is deleted. The dashboard, how-to, traceability and app-field
sheets are not data.

A compliance status in the file becomes an evaluation only with a date and
evidence: a label alone is never carried forward as a verified conclusion
(HSP-613). Workbook actions become tracked actions once (matched on their
ACT-LEG ID afterwards); the action tracker is then their record.
"""
import re
from datetime import datetime

from django.db import transaction

from apps.context.importer import _cell_text, _date, _eq, _owner, _starts, norm
from apps.context.services import ContextServiceError
from .constants import Applicability, ComplianceStatus, Kind, Priority
from .models import Decision, LegalSource, Renewal, Requirement
from .services import (
    DECISION_FIELDS, RENEWAL_FIELDS, REQUIREMENT_FIELDS, SOURCE_FIELDS, _plain, live, parse_refs, record_evaluation,
    save_decision, save_renewal, save_requirement, save_source,
)

SOURCE_COLUMNS = [
    ('code', _eq('SOURCE ID')), ('title', _starts('LEGISLATION')), ('citation', _eq('CITATION')),
    ('topic', _eq('TOPIC')), ('status', _eq('SOURCE STATUS')), ('note', _starts('RESEARCH')),
    ('legacy_location', _starts('LEGACY LOCATION')), ('url', _starts('PUBLIC SOURCE URL')),
    ('verification', _eq('VERIFICATION')), ('checked_on', _starts('LAST CHECKED')),
    ('_superseded_by', _starts('SUPERSEDED BY')),
]
LEGAL_COLUMNS = [
    ('ref', _eq('OBLIGATION ID')), ('_source', _eq('INSTRUMENT ID')), ('theme', _eq('THEME')),
    ('clause', _starts('EXACT SECTION')), ('requirement', _starts('GPS FACING OBLIGATION')),
    ('trigger', _starts('TRIGGER')), ('sites', _starts('SITE')), ('accountable', _eq('ACCOUNTABLE OWNER')),
    ('supporting', _starts('SUPPORTING FUNCTION')), ('proposed_applicability', _starts('INITIAL APPLICABILITY')),
    ('applicability', _eq('VALIDATED APPLICABILITY')), ('applicability_reason', _starts('APPLICABILITY JUSTIFICATION')),
    ('required_evidence', _eq('REQUIRED EVIDENCE')), ('cadence', _eq('EVALUATION CADENCE')),
    ('regulator', _starts('REGULATOR')), ('_evidence_reference', _eq('EVIDENCE REFERENCE')),
    ('_status', _eq('COMPLIANCE STATUS')), ('_last_assessed', _eq('LAST ASSESSED')),
    ('review_due', _starts('NEXT REVIEW')), ('action_refs', _starts('GAP CORRECTIVE ACTION')),
    ('priority', _starts('RISK PRIORITY')), ('_verified_by', _eq('EVIDENCE VERIFIED BY')),
    ('source_url', _eq('SOURCE URL')), ('caution', _starts('LEGAL VALIDATION')),
    ('owner', _eq('OWNER')),
]
OTHER_COLUMNS = [
    ('ref', _eq('OTHER REQ ID')), ('party', _eq('SOURCE PARTY')), ('source_type', _eq('SOURCE TYPE')),
    ('requirement', _starts('REQUIREMENT')), ('trigger', _eq('APPLIES WHEN')),
    ('supporting', _eq('APPLICABLE FUNCTIONS')), ('accountable', _eq('ACCOUNTABLE OWNER')),
    ('required_evidence', _eq('REQUIRED EVIDENCE')), ('document_version', _starts('DOCUMENT CLAUSE VERSION')),
    ('applicability', _eq('APPLICABILITY STATUS')), ('applicability_reason', _starts('APPLICABILITY JUSTIFICATION')),
    ('_status', _eq('COMPLIANCE STATUS')), ('_last_assessed', _eq('LAST ASSESSED')),
    ('review_due', _starts('NEXT REVIEW')), ('action_refs', _eq('ACTION ID')),
    ('source_url', _starts('SOURCE LINK')), ('_evidence_reference', _eq('EVIDENCE REFERENCE')),
    ('_verified_by', _eq('EVIDENCE VERIFIED BY')), ('owner', _eq('OWNER')),
]
RENEWAL_COLUMNS = [
    ('ref', _eq('RENEWAL ID')), ('_requirement', _starts('OBLIGATION OTHER ID')),
    ('document_type', _starts('DOCUMENT APPROVAL TYPE')), ('holder', _starts('GPS LEGAL HOLDER')),
    ('asset', _starts('ASSET')), ('required', _starts('REQUIRED')), ('number', _starts('CERTIFICATE LICENCE')),
    ('issue_date', _eq('ISSUE DATE')), ('expiry_date', _eq('EXPIRY DATE')),
    ('internal_review_by', _starts('INTERNAL REVIEW')), ('accountable', _eq('ACCOUNTABLE OWNER')),
    ('evidence_location', _starts('LATEST EVIDENCE')), ('action_refs', _eq('ACTION ID')),
    ('notes', _starts('NOTES')),
]
DECISION_COLUMNS = [
    ('ref', _eq('DECISION ID')), ('requirement_refs', _eq('OBLIGATION IDS')), ('question', _starts('QUESTION')),
    ('evidence_required', _starts('EVIDENCE OR LEGAL OPINION')), ('proposed', _eq('PROPOSED CLASSIFICATION')),
    ('outcome', _eq('VALIDATED OUTCOME')), ('reviewer', _eq('RESPONSIBLE REVIEWER')),
    ('decided_on', _eq('DECISION DATE')), ('reference', _starts('REFERENCE')), ('follow_up', _starts('CHANGE IMPACT')),
]
ACTION_COLUMNS = [
    ('ref', _eq('ACTION ID')), ('related', _starts('RELATED LEGAL')), ('gap', _starts('SOURCE FINDING')),
    ('action', _eq('REQUIRED ACTION')), ('owner', _eq('OWNER')), ('priority', _eq('PRIORITY')),
    ('raised', _eq('DATE RAISED')), ('due', _eq('DUE DATE')), ('status', _eq('STATUS')),
    ('comments', _starts('ESCALATION')),
]
# table → (key header, extra header that must be present, columns)
TABLES = {
    'sources': ('SOURCE ID', None, SOURCE_COLUMNS),
    'legal': ('OBLIGATION ID', 'INSTRUMENT ID', LEGAL_COLUMNS),
    'other': ('OTHER REQ ID', None, OTHER_COLUMNS),
    'renewals': ('RENEWAL ID', None, RENEWAL_COLUMNS),
    'decisions': ('DECISION ID', None, DECISION_COLUMNS),
    'actions': ('ACTION ID', 'REQUIRED ACTION', ACTION_COLUMNS),
}
ORDER = ['sources', 'legal', 'other', 'renewals', 'decisions', 'actions']

LABELS = {
    'requirement': 'Requirement', 'source': 'Instrument', 'clause': 'Exact clause', 'applicability': 'Applicability',
    'proposed_applicability': 'Initial applicability', 'applicability_reason': 'Applicability justification',
    'review_due': 'Next review', 'accountable': 'Accountable owner', 'supporting': 'Supporting functions',
    'required_evidence': 'Required evidence', 'cadence': 'Evaluation cadence', 'action_refs': 'Action IDs',
    'source_url': 'Source URL', 'caution': 'Legal validation / caution', 'party': 'Source / party',
    'source_type': 'Source type', 'trigger': 'Trigger / applies when', 'document_version': 'Document version',
    'title': 'Legislation / instrument', 'superseded_by': 'Superseded by', 'checked_on': 'Last checked',
    'requirement_refs': 'Obligation IDs', 'expiry_date': 'Expiry date', 'issue_date': 'Issue date',
    'document_type': 'Document / approval type',
}


def _header(ws):
    for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 12), values_only=True), start=1):
        headers = [norm(v) for v in row]
        for table, (key, extra, _) in TABLES.items():
            if headers and headers[0] == key and (extra is None or extra in headers):
                return table, r_idx, headers
    return None, None, []


def is_legal(wb) -> bool:
    return any(_header(ws)[0] in ('legal', 'other') for ws in wb.worksheets)


def read(wb) -> tuple[list[dict], dict]:
    rows, meta = [], {'document_number': '', 'revision': '', 'tables': []}
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 3), values_only=True):
            for value in row:
                text = _cell_text(value)
                if m := re.search(r'\b(GPS-HS[FP]-\d{3}-\d{2,3})\b', text):
                    meta['document_number'] = meta['document_number'] or m.group(1)
                if m := re.search(r'\bRev\.?\s*(\d{1,3})\b', text, re.I):
                    meta['revision'] = meta['revision'] or m.group(1)
        table, header_row, headers = _header(ws)
        if table is None:
            continue
        meta['tables'].append({'table': table, 'sheet': ws.title})
        columns, mapping, used = TABLES[table][2], {}, set()
        for idx, h in enumerate(headers):
            for fld, test in columns:
                if h and fld not in used and test(h):
                    mapping[idx] = fld
                    used.add(fld)
                    break
        for r_idx, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
            values = {fld: (raw.date().isoformat() if isinstance(raw := (row[i] if i < len(row) else None), datetime)
                            else _cell_text(raw)) for i, fld in mapping.items()}
            ref = values.get('ref', values.get('code', '')).upper()
            if not ref:
                continue
            rows.append({'sheet': ws.title, 'row': r_idx, 'table': table, 'ref': ref, 'values': values})
    return rows, meta


def _choice(text: str, choices, what: str):
    if not text:
        return None
    key = norm(text).replace('NON COMPLIANT', 'NONCOMPLIANT')
    for value, label in choices:
        if key in (norm(value), norm(label).replace('NON COMPLIANT', 'NONCOMPLIANT')):
            return value
    raise ValueError(f"'{text}' is not a valid {what} ({', '.join(label for _, label in choices)})")


def _url(text: str) -> str:
    return text if re.match(r'^https?://', text or '') else ''


class _Run:
    def __init__(self, organization_id, by, batch):
        self.org, self.by, self.batch = organization_id, by, batch
        self.owners, self.results = {}, []
        self.sources = {s.code: s for s in live(LegalSource, organization_id)}
        self.reqs = {r.ref: r for r in live(Requirement, organization_id)}
        self.claimed: dict[str, set] = {t: set() for t in TABLES}

    def result(self, row, title):
        r = {'sheet': row['sheet'], 'row': row['row'], 'ref': row['ref'], 'file_ref': row['ref'], 'title': title[:140],
             'status': 'error', 'changes': [], 'messages': []}
        self.results.append(r)
        return r

    def apply(self, row, result, entry, fields, save, data):
        """Save one record and report what changed (inside a savepoint so one bad row doesn't stop the rest)."""
        if row['ref'] in self.claimed[row['table']]:
            result['messages'].append(f"{row['ref']} appears more than once in the file; only the first row is used.")
            return None
        try:
            with transaction.atomic():
                before = {f: _plain(getattr(entry, f)) for f in fields} if entry else {}
                saved = save(data, entry)
                after = {f: _plain(getattr(saved, f)) for f in fields}
                result['changes'] = [{'field': f, 'label': LABELS.get(f, f.replace('_', ' ').capitalize()),
                                      'before': before.get(f), 'after': after[f]} for f in fields
                                     if f != 'position' and before.get(f) != after[f]
                                     and (entry or after[f] not in (None, '', 0))]
                result['status'] = 'new' if entry is None else ('changed' if result['changes'] else 'unchanged')
                self.claimed[row['table']].add(row['ref'])
                return saved
        except (ContextServiceError, ValueError) as exc:
            result['messages'].append(str(exc))
            return None

    # ── tables ──

    def source(self, row):
        v, result = row['values'], self.result(row, f"{row['ref']} {row['values'].get('title', '')}")
        data = {f: v[f] for f in SOURCE_FIELDS if f in v}
        try:
            if 'url' in data:
                data['url'] = _url(data['url'])
            if 'checked_on' in data:
                data['checked_on'] = _date(data['checked_on'])
        except ValueError as exc:
            result['messages'].append(str(exc))
            return
        entry = self.sources.get(row['ref'])
        saved = self.apply(row, result, entry, SOURCE_FIELDS,
                           lambda d, e: save_source(organization_id=self.org, data=d, by=self.by, source=e,
                                                    batch=self.batch, note=self.note(row)), data)
        if saved:
            self.sources[saved.code] = saved

    def supersessions(self, rows):
        for row in rows:
            target = row['values'].get('_superseded_by', '').upper()
            source = self.sources.get(row['ref'])
            if target and source and self.sources.get(target) and source.superseded_by_id != self.sources[target].pk:
                save_source(organization_id=self.org, data={'superseded_by': self.sources[target]}, by=self.by,
                            source=source, batch=self.batch, note=self.note(row))

    def requirement(self, row):
        v, kind = row['values'], Kind.LEGAL if row['table'] == 'legal' else Kind.OTHER
        result = self.result(row, f"{v.get('theme') or v.get('party', '')} · {v.get('requirement', '')}".strip(' ·'))
        data = {f: v[f] for f in REQUIREMENT_FIELDS if f in v}
        data['kind'] = kind
        try:
            for f in ('applicability', 'proposed_applicability'):
                if f in data:
                    data[f] = _choice(data[f], Applicability.choices, 'applicability') or (
                        Applicability.TO_VALIDATE if f == 'applicability' else '')
            if 'priority' in data:
                data['priority'] = _choice(data['priority'], Priority.choices, 'priority') or Priority.TO_PRIORITISE
            if 'review_due' in data:
                data['review_due'] = _date(data['review_due'])
            if 'owner' in data:
                data['owner'] = _owner(self.org, data['owner'], self.owners)
            if '_source' in v:
                code = v['_source'].upper()
                if code and code not in self.sources:
                    raise ValueError(f'Instrument {code} is not in the legal sources; add it to 04 Legal Sources.')
                data['source'] = self.sources.get(code)
            status = _choice(v.get('_status', ''), ComplianceStatus.choices, 'compliance status')
            last = _date(v.get('_last_assessed', ''))
        except ValueError as exc:
            result['messages'].append(str(exc))
            return
        entry = self.reqs.get(row['ref'])
        if entry is None:
            data['ref'] = row['ref']
        saved = self.apply(row, result, entry, [f for f in REQUIREMENT_FIELDS if f != 'kind'],
                           lambda d, e: save_requirement(organization_id=self.org, data=d, by=self.by, requirement=e,
                                                         batch=self.batch, note=self.note(row)), data)
        if saved is None:
            return
        self.reqs[saved.ref] = saved
        self.evaluation(row, result, saved, status, last, v)

    def evaluation(self, row, result, req, status, last, v):
        """A status in the file other than the app's becomes an evaluation, if it has a date and evidence."""
        if not status or status == req.status:
            return
        previous = req.get_status_display()
        if status == ComplianceStatus.NOT_ASSESSED:
            result['messages'].append(f'The file shows Not assessed; the app keeps {req.get_status_display()} '
                                      f'from its latest evaluation.')
            return
        if not last:
            result['messages'].append(f'Compliance status "{v["_status"]}" not recorded: it needs the Last assessed date '
                                      'and evidence (a label alone is not a verified conclusion, HSP-613).')
            return
        try:
            with transaction.atomic():
                ev = record_evaluation(requirement=req, by=self.by, batch=self.batch, from_import=True,
                                       evaluator_name=v.get('_verified_by', ''),
                                       data={'status': status, 'evaluated_on': last,
                                             'evidence_reference': v.get('_evidence_reference', ''),
                                             'finding': v.get('caution', '') if status != ComplianceStatus.COMPLIANT else '',
                                             'next_review': req.review_due if req.review_due and req.review_due > last
                                             else None})
        except ContextServiceError as exc:
            result['messages'].append(f'Compliance status not recorded: {exc}')
            return
        result['changes'].append({'field': 'status', 'label': f'Compliance status (evaluation {ev.number})',
                                  'before': previous, 'after': ev.get_status_display()})
        if result['status'] == 'unchanged':
            result['status'] = 'changed'

    def renewal(self, row):
        v = row['values']
        result = self.result(row, f"{v.get('document_type', '')} · {v.get('asset', '')}".strip(' ·'))
        data = {f: v[f] for f in RENEWAL_FIELDS if f in v}
        try:
            for f in ('issue_date', 'expiry_date', 'internal_review_by'):
                if f in data:
                    data[f] = _date(data[f])
            if '_requirement' in v:
                refs = parse_refs(v['_requirement'])
                data['requirement'] = self.reqs.get(refs[0]) if refs else None
                if refs and data['requirement'] is None:
                    raise ValueError(f'{refs[0]} is not in the register.')
        except ValueError as exc:
            result['messages'].append(str(exc))
            return
        entry = live(Renewal, self.org).filter(ref=row['ref']).first()
        if entry is None:
            data['ref'] = row['ref']
        self.apply(row, result, entry, RENEWAL_FIELDS,
                   lambda d, e: save_renewal(organization_id=self.org, data=d, by=self.by, renewal=e, batch=self.batch,
                                             note=self.note(row)), data)

    def decision(self, row):
        v = row['values']
        result = self.result(row, v.get('question', ''))
        data = {f: v[f] for f in DECISION_FIELDS if f in v}
        try:
            if 'decided_on' in data:
                data['decided_on'] = _date(data['decided_on'])
        except ValueError as exc:
            result['messages'].append(str(exc))
            return
        unknown = [r for r in parse_refs(v.get('requirement_refs', '')) if r not in self.reqs]
        if unknown:
            result['messages'].append(f"Not in the register: {', '.join(unknown)}.")
        entry = live(Decision, self.org).filter(ref=row['ref']).first()
        if entry is None:
            data['ref'] = row['ref']
        self.apply(row, result, entry, DECISION_FIELDS,
                   lambda d, e: save_decision(organization_id=self.org, data=d, by=self.by, decision=e,
                                              batch=self.batch, note=self.note(row)), data)

    def action(self, row):
        """A workbook action becomes a tracked action the first time; afterwards the tracker is its record."""
        from apps.corrective_actions.constants import CAPriority, CASource, CAType
        from apps.corrective_actions.models import CorrectiveAction
        from apps.corrective_actions.services import CAServiceError, CorrectiveActionService
        v = row['values']
        result = self.result(row, v.get('action', ''))
        existing = CorrectiveAction.objects.filter(organization_id=self.org, is_deleted=False).filter(
            source_reference=row['ref']).first() or CorrectiveAction.objects.filter(
            organization_id=self.org, is_deleted=False, reference_number=row['ref']).first()
        if existing:
            result.update(status='unchanged', ref=existing.reference_number,
                          messages=[f'Tracked as {existing.reference_number} ({existing.get_status_display()}); '
                                    'update it in the action tracker.'])
            return
        if not v.get('action'):
            result['messages'].append('No required action stated.')
            return
        refs = parse_refs(v.get('related', ''))
        linked = next((self.reqs[r] for r in refs if r in self.reqs), None)
        description = '\n'.join(filter(None, [
            f"Gap: {v.get('gap')}" if v.get('gap') else '', f"Workbook owner: {v.get('owner')}" if v.get('owner') else '',
            f"Related: {v.get('related')}" if v.get('related') else '', v.get('comments', ''),
            f'Imported from {self.batch.file_name}, {row["sheet"]} row {row["row"]}.']))
        try:
            due = _date(v.get('due', ''))
            priority = _choice(v.get('priority', ''), CAPriority.choices, 'priority') or CAPriority.MEDIUM
            with transaction.atomic():
                ca = CorrectiveActionService.create_ca(created_by=self.by, data={
                    'title': v['action'][:255], 'description': description, 'action_type': CAType.CORRECTIVE,
                    'priority': priority, 'target_date': due, 'source_reference': row['ref'],
                    'source_type': CASource.LEGAL_EVALUATION if linked else CASource.OTHER,
                    'source_legal_review': linked,
                })
        except (ValueError, CAServiceError) as exc:
            result['messages'].append(str(exc))
            return
        result.update(status='new', ref=ca.reference_number, changes=[
            {'field': 'action', 'label': 'Tracked action', 'before': None, 'after': f'{ca.reference_number} {ca.title[:80]}'},
            {'field': 'link', 'label': 'Linked to', 'before': None, 'after': linked.ref if linked else 'No register entry'}])

    def note(self, row):
        return f'{self.batch.file_name}, {row["sheet"]} row {row["row"]}'


def run(*, organization_id, rows: list, by, batch, meta: dict) -> dict:
    """Apply the rows (inside the caller's transaction); returns the per-row outcome."""
    r = _Run(organization_id, by, batch)
    by_table = {t: [row for row in rows if row['table'] == t] for t in ORDER}
    for row in by_table['sources']:
        r.source(row)
    r.supersessions(by_table['sources'])
    for row in by_table['legal'] + by_table['other']:
        r.requirement(row)
    for row in by_table['renewals']:
        r.renewal(row)
    for row in by_table['decisions']:
        r.decision(row)
    for row in by_table['actions']:
        r.action(row)
    present = {row['table'] for row in rows}
    not_in_file = []
    if 'sources' in present:
        not_in_file += [c for c in r.sources if c not in r.claimed['sources']]
    for table, kind in (('legal', Kind.LEGAL), ('other', Kind.OTHER)):
        if table in present:
            not_in_file += [ref for ref, q in r.reqs.items() if q.kind == kind and ref not in r.claimed[table]]
    if 'renewals' in present:
        not_in_file += [x.ref for x in live(Renewal, organization_id) if x.ref not in r.claimed['renewals']]
    if 'decisions' in present:
        not_in_file += [x.ref for x in live(Decision, organization_id) if x.ref not in r.claimed['decisions']]
    counts = {s: sum(1 for x in r.results if x['status'] == s) for s in ('new', 'changed', 'unchanged', 'error')}
    return {'rows': r.results, 'counts': counts, 'unmatched_departments': [], 'departments_added': [],
            'sources_added': [], 'not_in_file': sorted(not_in_file)}
