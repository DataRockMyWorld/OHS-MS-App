"""
Import of the GPS objectives workbooks through the shared upload → dry-run
preview → apply flow. Sheets are recognised by their headers:

- register (2027 layout): 'Description of Objectives' with Q1–Q4 scores;
- plan, management summary, performance monitoring and programme implementation
  (2026 layout; an export of either layout carries the last three).

Objectives match on year and number; indicators and steps on the app's No
column, else on their wording. Nothing is deleted. Without its own sheets, the
2027 register's numbered actions become steps and its overall target becomes
the main indicator. An import never approves a proposed register: only a
performance record, on the import that first creates its year, brings in the
approval dated on its cover.
"""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.context.importer import ImportError_, _cell_text, _choice, _date, _eq, _owner, _starts, norm
from apps.context.services import ContextServiceError
from .constants import DOCUMENT_NUMBER, PERIODS, YEAR_TO_DATE, Assessment, Layout, Result, Rule, Source, StepStatus, Unit, YearStatus
from .models import Indicator, Objective, ObjectiveYear, ProgrammeStep
from .services import (
    INDICATOR_FIELDS, OBJECTIVE_FIELDS, STEP_FIELDS, YEAR_FIELDS, _plain, approve_year, assess, create_year, latest, live,
    record_measurement, record_score, save_indicator, save_objective, save_step, update_year,
)

REGISTER_COLUMNS = [
    ('_number', _eq('SR NO')), ('title', _eq('DESCRIPTION OF OBJECTIVES')), ('present_status', _eq('PRESENT STATUS')),
    ('target', _eq('SET TARGET')), ('time_frame', _eq('TIME FRAME')), ('derived_from', _eq('DERIVED FROM')),
    ('legal_refs', _starts('LEGAL')), ('_actions', _eq('ACTION')), ('responsibility', _eq('RESPONSIBILITY')),
    ('budget', _eq('BUDGET')), ('remark', _eq('REMARK')), ('criteria', _eq('KEY PERFORMANCE CRITERIA')),
    ('expected_results', _starts('EXPECTED RESULTS')), ('weight', _eq('WEIGHT')),
    ('_q1', _eq('Q1')), ('_q2', _eq('Q2')), ('_q3', _eq('Q3')), ('_q4', _eq('Q4')),
    ('overall_target', _eq('OVERALL TARGET')), ('evidence_reference', _starts('REFERENCED DOCUMENTED EVIDENCE')),
    ('result', _eq('RESULT')), ('_e1', _eq('Q1 EVIDENCE')), ('_e2', _eq('Q2 EVIDENCE')), ('_e3', _eq('Q3 EVIDENCE')),
    ('_e4', _eq('Q4 EVIDENCE')),
]
PLAN_COLUMNS = [
    ('_number', _eq('ID')), ('title', _eq('OBJECTIVE')), ('present_status', _eq('BASELINE')), ('target', _eq('TARGET')),
    ('derived_from', _eq('BASIS')), ('responsibility', _eq('RESPONSIBILITY')), ('programme', _eq('PLANNED PROGRAMME')),
    ('expected_results', _eq('EXPECTED OUTCOME')), ('time_frame', _starts('TIME FRAME')),
    ('monitoring_frequency', _eq('MONITORING FREQUENCY')), ('criteria', _starts('KPI')), ('budget', _starts('RESOURCES')),
    ('smart_assessment', _eq('SMART ASSESSMENT')), ('evidence_reference', _starts('EVIDENCE REFERENCE')),
]
SUMMARY_COLUMNS = [
    ('_number', _eq('ID')), ('short_title', _eq('OBJECTIVE')), ('weight', _eq('WEIGHT')),
    ('assessment', _eq('TARGET ASSESSMENT')), ('evaluation', _eq('MANAGEMENT EVALUATION')),
    ('evidence_to_retrieve', _eq('EVIDENCE TO RETRIEVE')), ('review_owner', _eq('OWNER')),
    ('follow_up', _eq('WHAT HAPPENS NEXT')), ('owner', _eq('APP OWNER')),
]
MONITORING_COLUMNS = [
    ('_number', _eq('ID')), ('name', _eq('INDICATOR')), ('target', _eq('TARGET')), ('_actual', _eq('ACTUAL')),
    ('unit', _eq('UNIT')), ('rule', _eq('RULE')), ('_assessment', _eq('ASSESSMENT')), ('period_note', _eq('PERIOD')),
    ('evidence_source', _eq('EVIDENCE SOURCE')), ('notes', _eq('NOTES')), ('_part', _eq('NO')),
    ('source', _eq('FIGURE FROM')), ('_period', _eq('ACTUAL FOR')), ('_as_of', _eq('ACTUAL AS OF')),
    ('_evidence', _eq('ACTUAL EVIDENCE')), ('_note', _eq('ACTUAL NOTE')), ('override_reason', _eq('OVERRIDE REASON')),
]
STEP_COLUMNS = [
    ('_number', _eq('ID')), ('action', _eq('ACTIVITY')), ('timing', _eq('ORIGINAL TIMING')),
    ('status', _eq('IMPLEMENTATION STATUS')), ('progress', _starts('REPORTED PROGRESS')),
    ('evidence', _eq('EVIDENCE TO RETRIEVE')), ('_part', _eq('NO')), ('due_date', _eq('DUE DATE')),
    ('responsible', _eq('RESPONSIBLE')),
]
# table → (headers that identify it, columns)
TABLES = {
    'register': ({'SR NO', 'DESCRIPTION OF OBJECTIVES'}, REGISTER_COLUMNS),
    'plan': ({'ID', 'OBJECTIVE', 'BASELINE'}, PLAN_COLUMNS),
    'summary': ({'ID', 'OBJECTIVE', 'TARGET ASSESSMENT'}, SUMMARY_COLUMNS),
    'monitoring': ({'ID', 'INDICATOR', 'ACTUAL'}, MONITORING_COLUMNS),
    'steps': ({'ID', 'ACTIVITY', 'IMPLEMENTATION STATUS'}, STEP_COLUMNS),
}
NUMERIC = {'weight', 'target', '_actual'}

LABELS = {
    'title': 'Objective', 'short_title': 'Short title', 'present_status': 'Present status', 'legal_refs': 'Legal and other',
    'criteria': 'Key performance criteria', 'overall_target': 'Overall target', 'review_owner': 'Owner (review)',
    'evidence_reference': 'Evidence of review', 'smart_assessment': 'SMART assessment', 'override': 'Assessment set by HSE',
}
MONTH = 'January February March April May June July August September October November December'.split()


# ── Reading ─────────────────────────────────────────────────────────────────────

def _header(ws):
    for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 60), values_only=True), start=1):
        headers = [norm(v) for v in row]
        for table, (needed, _) in TABLES.items():
            if needed <= set(headers):
                return table, r_idx, headers
    return None, None, []


def is_objectives(wb) -> bool:
    return any(_header(ws)[0] in ('register', 'plan') for ws in wb.worksheets)


def _text(value) -> str:
    return value.date().isoformat() if isinstance(value, datetime) else _cell_text(value)


def _cover(ws, meta) -> None:
    """Document control, written either as 'Prepared by: X' in one cell or over two."""
    labels = {'revision': r'Revision', 'prepared_by': r'Prepared by', 'checked_by': r'Checked by',
              'approver': r'Approved by', 'approval_date': r'Approval date', 'document_number': r'Document number'}
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 60), values_only=True):
        cells = [_text(v) for v in row]
        for i, text in enumerate(cells):
            if m := re.search(r'OBJECTIVES\b.*?\b(20\d\d)\b', text, re.I | re.S):
                meta['year'] = meta['year'] or int(m.group(1))
            if re.match(r'Reporting cut-?off', text, re.I):
                meta['reporting_note'] = meta['reporting_note'] or text
                if m := re.search(r'\d{1,2} \w+ 20\d\d', text):
                    try:
                        meta['cut_off'] = _date(m.group(0)).isoformat()
                    except ValueError:
                        pass
            for key, label in labels.items():
                if not meta[key] and (m := re.match(rf'{label}\s*:\s*(.*)$', text, re.I | re.S)):
                    meta[key] = m.group(1).strip() or next((c for c in cells[i + 1:i + 2] if c), '')


def read(wb) -> tuple[list[dict], dict]:
    meta = dict.fromkeys(('revision', 'prepared_by', 'checked_by', 'approver', 'approval_date', 'document_number',
                          'reporting_note', 'cut_off'), '') | {'year': None, 'tables': [], 'sheets': []}
    rows = []
    _cover(wb.worksheets[0], meta)
    for ws in wb.worksheets:
        table, header_row, headers = _header(ws)
        if table is None:
            continue
        meta['tables'].append(table)
        meta['sheets'].append(ws.title)
        mapping, used = {}, set()
        for idx, h in enumerate(headers):
            for fld, test in TABLES[table][1]:
                if h and fld not in used and test(h):
                    mapping[idx] = fld
                    used.add(fld)
                    break
        for r_idx, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
            values = {fld: _text(row[i] if i < len(row) else None) for i, fld in mapping.items()}
            number = values.pop('_number', '')
            if not re.fullmatch(r'\d{1,3}', number) or int(number) == 0:
                continue  # totals, notes and blank lines
            rows.append({'sheet': ws.title, 'row': r_idx, 'table': table, 'ref': number, 'values': values})
    if not meta['year']:
        raise ImportError_('The workbook does not say which year it is for. Its title should read '
                           '"OHS OBJECTIVES, TARGETS & PROGRAMS – 2027".')
    meta['layout'] = Layout.RECORD if 'plan' in meta['tables'] else Layout.REGISTER
    return rows, meta


# ── Converting ──────────────────────────────────────────────────────────────────

def _decimal(text: str, percent: bool) -> Decimal | None:
    """'0.95', '95%' and 95% formatted cells are all 95 when the figure is a percentage."""
    if not text:
        return None
    try:
        value = Decimal(text.replace('%', '').replace(',', '').strip())
    except InvalidOperation:
        raise ValueError(f"'{text}' is not a number")
    if percent and '%' not in text:
        value *= 100
    return value.quantize(Decimal('0.0001'))


def parse_target(text: str) -> tuple[Decimal, str] | None:
    """'≥95% quarterly availability' → (95, '>='); no sign means at least."""
    m = re.search(r'(≥|>=|≤|<=|<)?\s*(\d+(?:\.\d+)?)\s*%', text or '')
    if not m:
        return None
    rule = {'≤': Rule.AT_MOST, '<=': Rule.AT_MOST, '<': Rule.BELOW}.get(m.group(1), Rule.AT_LEAST)
    return Decimal(m.group(2)), rule


def split_steps(text: str) -> list[str]:
    """'1. Approve list\\n2. Check stock' → the numbered actions; [] when not numbered."""
    parts = re.split(r'(?:^|\n)\s*\d{1,2}[.)]\s*', text or '')
    return [p.strip() for p in parts[1:] if p.strip()]


def due_in(text: str, year: int) -> date | None:
    """A 'by 31 March' written in the action."""
    m = re.search(rf"\bby (\d{{1,2}}) ({'|'.join(MONTH)})\b", text)
    try:
        return date(year, MONTH.index(m.group(2)) + 1, int(m.group(1))) if m else None
    except ValueError:
        return None


# ── Applying ────────────────────────────────────────────────────────────────────

class _Run:
    def __init__(self, organization_id, by, batch, meta):
        self.org, self.by, self.batch, self.meta = organization_id, by, batch, meta
        self.results, self.claimed, self.owners, self.parts = [], set(), {}, set()
        self.year = ObjectiveYear.objects.filter(organization_id=organization_id, year=meta['year']).first()
        control = {f: meta.get(f, '') for f in YEAR_FIELDS}
        self.new_year = self.year is None
        if self.new_year:
            self.year = create_year(organization_id=organization_id, year=meta['year'], by=by, layout=meta['layout'],
                                    batch=batch, **{**control, 'document_number': control['document_number'] or DOCUMENT_NUMBER})
        else:
            update_year(self.year, data={k: v for k, v in control.items() if v}, by=by, batch=batch)
        self.objectives = {o.number: o for o in live(Objective, organization_id).filter(year=self.year)}
        self.kw = {'by': by, 'batch': batch, 'unlocked': self.new_year}

    def result(self, row, title):
        r = {'sheet': row['sheet'], 'row': row['row'], 'ref': row['ref'], 'file_ref': row['ref'], 'title': title[:140],
             'status': 'error', 'changes': [], 'messages': []}
        self.results.append(r)
        return r

    @staticmethod
    def compare(result, before, instance, fields):
        new = before is None
        for f in fields:
            old, now = None if new else before[f], _plain(getattr(instance, f))
            if old != now and not (new and now in (None, '')):
                result['changes'].append({'field': f, 'label': LABELS.get(f, f.replace('_', ' ').capitalize()),
                                          'before': old, 'after': now})
        result['status'] = 'new' if new else 'changed' if result['changes'] else 'unchanged'

    def guarded(self, result, fn):
        """One bad row reports its error and leaves the others alone."""
        try:
            with transaction.atomic():
                fn()
        except (ContextServiceError, ValueError) as exc:
            result.update(status='error', changes=[])
            result['messages'].append(str(exc))

    def note_change(self, result, label, before, after):
        result['changes'].append({'field': label, 'label': label, 'before': before, 'after': after})
        if result['status'] == 'unchanged':
            result['status'] = 'changed'

    # ── objectives ──

    def objective(self, row):
        v, number = row['values'], int(row['ref'])
        result = self.result(row, v.get('title', ''))
        if number in self.claimed:
            result['messages'].append(f'Number {number} appears more than once in the sheet; only the first row is used.')
            return
        self.claimed.add(number)

        def save():
            data = {f: v[f] for f in OBJECTIVE_FIELDS if f in v}
            if 'weight' in data:
                data['weight'] = _decimal(data['weight'], True)
            steps = split_steps(v.get('_actions', ''))
            if '_actions' in v and not steps:
                data['programme'] = v['_actions']
            entry = self.objectives.get(number)
            before = {f: _plain(getattr(entry, f)) for f in OBJECTIVE_FIELDS} if entry else None
            saved = save_objective(year=self.year, objective=entry, number=number, data=data, **self.kw)
            self.compare(result, before, saved, OBJECTIVE_FIELDS)
            result['ref'] = saved.ref
            if 'steps' not in self.meta['tables']:
                self.derived_steps(result, saved, steps)
            if 'monitoring' not in self.meta['tables'] and not live(Indicator, self.org).filter(objective=saved).exists():
                self.derived_indicators(result, saved)
            self.scores(result, saved, v)
            self.objectives[number] = saved
        self.guarded(result, save)

    def derived_steps(self, result, objective, steps):
        existing = {s.number: s for s in ProgrammeStep.objects.filter(objective=objective)}
        for n, text in enumerate(steps, start=1):
            step = existing.get(n)
            if step and (step.is_deleted or step.action == text):
                continue
            before = step.action if step else None
            data = {'action': text} if step else {'action': text, 'due_date': due_in(text, self.year.year)}
            saved = save_step(objective=objective, step=step, data=data, **self.kw)
            due = f' (due {saved.due_date:%d %b %Y})' if saved.due_date and not step else ''
            self.note_change(result, f'Programme step {n}', before, f'{text}{due}')

    def derived_indicators(self, result, objective):
        """The overall target becomes the main indicator; further measures named after ';' have no agreed target yet."""
        names = [re.sub(r'^separately\s+', '', n.strip(), flags=re.I) for n in objective.criteria.split(';') if n.strip()]
        for n, name in enumerate(names or [objective.title]):
            data = {'name': name[:500], 'notes': '' if n == 0 else 'Second measure named in the workbook; no target set.'}
            parsed = parse_target(objective.overall_target) if n == 0 else None
            if parsed:
                data['target'], data['rule'] = parsed
            if n == 0 and re.search(r'\bPI\b', f'{objective.target} {objective.overall_target}'):
                data['source'] = Source.PI_ACCEPTED
            i = save_indicator(objective=objective, data=data, **self.kw)
            shown = f'{i.rule} {_plain(i.target)}%' if i.target is not None else 'no target, so not scored'
            tracker = ' (figure from the PI tracker)' if i.source == Source.PI_ACCEPTED else ''
            self.note_change(result, f'Indicator {i.number}', None, f'{i.name}: {shown}{tracker}')

    def scores(self, result, objective, v):
        recorded = {s.quarter: s for s in objective.scores.all()}
        for q in (1, 2, 3, 4):
            text = v.get(f'_q{q}', '')
            if not text:
                continue
            now = recorded.get(q)
            evidence = v.get(f'_e{q}') or (now.evidence if now and str(now.score) == text else v.get('evidence_reference', ''))
            if now and (str(now.score), now.evidence) == (text, evidence):
                continue
            try:
                if text not in ('0', '1', '2', '3'):
                    raise ValueError(f"'{text}' is not a score from 0 to 3")
                record_score(objective=objective, quarter=q, score=int(text), evidence=evidence, by=self.by, batch=self.batch)
            except (ContextServiceError, ValueError) as exc:
                result['messages'].append(f'Q{q} score not recorded: {exc}')
                continue
            self.note_change(result, f'Q{q} score', now.score if now else None, int(text))

    def find(self, row, result):
        objective = self.objectives.get(int(row['ref']))
        if objective is None:
            result['messages'].append(f"Objective {row['ref']} is not in the {self.year.year} register.")
        return objective

    def summary(self, row):
        v = row['values']
        result = self.result(row, v.get('short_title', ''))
        if not (objective := self.find(row, result)):
            return

        def save():
            data = {f: v[f] for f in OBJECTIVE_FIELDS if f in v}
            if data.get('short_title') == objective.title:
                data.pop('short_title')  # exported in place of a blank short title
            if 'weight' in data:
                data['weight'] = _decimal(data['weight'], True)
            if 'assessment' in data:
                data['assessment'] = _choice(data['assessment'], Assessment.choices, 'target assessment')
            if 'owner' in data:
                data['owner'] = _owner(self.org, data['owner'], self.owners)
            before = {f: _plain(getattr(objective, f)) for f in OBJECTIVE_FIELDS}
            saved = save_objective(year=self.year, objective=objective, data=data, **self.kw)
            self.compare(result, before, saved, OBJECTIVE_FIELDS)
            result['ref'] = saved.ref
        self.guarded(result, save)

    # ── indicators and steps ──

    def match(self, model, objective, v, text_field):
        """The existing row: by the app's No column, else by wording."""
        parts = list(live(model, self.org).filter(objective=objective))
        if v.get('_part'):
            return next((p for p in parts if str(p.number) == v['_part']), None)
        return next((p for p in parts if norm(getattr(p, text_field)) == norm(v.get(text_field))
                     and (model, p.pk) not in self.parts), None)

    def indicator(self, row):
        v = row['values']
        result = self.result(row, v.get('name', ''))
        if not (objective := self.find(row, result)):
            return

        def save():
            entry = self.match(Indicator, objective, v, 'name')
            data = {f: v[f] for f in ('name', 'period_note', 'evidence_source', 'notes') if f in v}
            data['unit'] = _choice(v.get('unit', ''), Unit.choices, 'unit') or Unit.PERCENT
            percent = data['unit'] == Unit.PERCENT
            if 'target' in v:
                data['target'] = _decimal(v['target'], percent)
            if v.get('rule'):
                rule = {'≥': '>=', '≤': '<='}.get(v['rule'], v['rule'])
                if rule not in Rule.values:
                    raise ValueError(f"'{v['rule']}' is not a rule (>=, <= or <)")
                data['rule'] = rule
            if v.get('source'):
                data['source'] = _choice(v['source'], Source.choices, 'figure source')
            actual = _decimal(v.get('_actual', ''), percent)
            stated = v.get('_assessment', '')
            if stated:
                label = next((c for c, text in Result.choices if norm(text) == norm(stated)), None)
                if label is None:
                    data['reference_label'] = stated
                else:
                    probe = Indicator(target=data.get('target'), rule=data.get('rule') or Rule.AT_LEAST)
                    data['reference_label'] = ''
                    data['override'] = '' if assess(probe, actual) == label else label
                    data['override_reason'] = '' if not data['override'] else (
                        v.get('override_reason') or (entry.override_reason if entry and entry.override == label else '')
                        or v.get('notes') or f'As stated in {self.batch.file_name}')
            before = {f: _plain(getattr(entry, f)) for f in INDICATOR_FIELDS} if entry else None
            saved = save_indicator(objective=objective, indicator=entry, data=data, **self.kw)
            self.parts.add((Indicator, saved.pk))
            self.compare(result, before, saved, INDICATOR_FIELDS)
            result['ref'] = f'{objective.ref}.{saved.number}'
            if actual is not None:
                self.actual(result, saved, actual, v)
        self.guarded(result, save)

    def actual(self, result, indicator, value, v):
        now = latest(indicator)
        if now and now.value == value and (not v.get('_evidence') or v['_evidence'] == now.evidence):
            return
        year_end = date(self.year.year, 12, 31)
        as_of = _date(v.get('_as_of') or self.meta.get('cut_off', '')) or min(timezone.localdate(), year_end)
        if now and now.as_of > as_of:
            result['messages'].append(f'The app has a later figure ({_plain(now.value)} as of {now.as_of:%d %b %Y}); it is kept.')
            return
        period = v.get('_period') or YEAR_TO_DATE
        if period not in PERIODS:
            raise ValueError(f"'{period}' is not a period (YTD, Q1–Q4 or M01–M12)")
        record_measurement(indicator=indicator, period=period, value=value, as_of=as_of, by=self.by, batch=self.batch,
                           evidence=v.get('_evidence') or v.get('evidence_source') or f'As reported in {self.batch.file_name}',
                           note=v.get('_note', ''))
        self.note_change(result, f'Actual ({period})', _plain(now.value) if now else None, _plain(value))

    def step(self, row):
        v = row['values']
        result = self.result(row, v.get('action', ''))
        if not (objective := self.find(row, result)):
            return

        def save():
            entry = self.match(ProgrammeStep, objective, v, 'action')
            data = {f: v[f] for f in STEP_FIELDS if f in v}
            if 'status' in data:
                data['status'] = _choice(data['status'], StepStatus.choices, 'implementation status') or StepStatus.NOT_STARTED
            if 'due_date' in data:
                data['due_date'] = _date(data['due_date'])
            before = {f: _plain(getattr(entry, f)) for f in STEP_FIELDS} if entry else None
            saved = save_step(objective=objective, step=entry, data=data, **self.kw)
            self.parts.add((ProgrammeStep, saved.pk))
            self.compare(result, before, saved, STEP_FIELDS)
            result['ref'] = f'{objective.ref}.{saved.number}'
        self.guarded(result, save)

    def approval(self):
        """A new performance record brings the approval on its cover; a register's approval is recorded in the app."""
        try:
            on = _date(self.meta.get('approval_date', ''))
        except ValueError:
            on = None  # 'Pending'
        if not on:
            return
        row = {'sheet': 'Document control', 'row': '', 'ref': str(self.year.year)}
        if self.new_year and self.meta['layout'] == Layout.RECORD:
            result = self.result(row, f'Approval of the {self.year.year} register')

            def save():
                approve_year(self.year, approved_by_name=self.meta.get('approver', ''), approved_on=on, by=self.by,
                             batch=self.batch, evidence=f'As stated on the cover of {self.batch.file_name}')
                result['status'] = 'new'
                self.note_change(result, 'Approved', None, f"{self.meta['approver']}, {on:%d %b %Y}")
            self.guarded(result, save)
        elif self.year.status == YearStatus.PROPOSED:
            result = self.result(row, f'Approval of the {self.year.year} register')
            result['status'] = 'unchanged'
            result['messages'].append('The file shows an approval date. Record the approval in the app, with its evidence.')


def run(*, organization_id, rows: list, by, batch, meta: dict) -> dict:
    """Apply the rows (inside the caller's transaction); returns the per-row outcome."""
    r = _Run(organization_id, by, batch, meta)
    for tables, handle in ((('register', 'plan'), r.objective), (('summary',), r.summary),
                           (('monitoring',), r.indicator), (('steps',), r.step)):
        for row in rows:
            if row['table'] in tables:
                handle(row)
    r.approval()
    counts = {s: sum(1 for x in r.results if x['status'] == s) for s in ('new', 'changed', 'unchanged', 'error')}
    return {'rows': r.results, 'counts': counts, 'unmatched_departments': [], 'departments_added': [],
            'sources_added': [], 'not_in_file': [o.ref for n, o in sorted(r.objectives.items()) if n not in r.claimed]}
