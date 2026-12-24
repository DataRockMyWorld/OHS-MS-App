"""
Import and export of the controlled training workbooks.

GPS-HRF-720-004 Competence & Training Management (Multi-Year): Cover Page, Employees,
Catalogue, Role Matrix, Live Assessment, Training Records, Plan Register, the yearly
delivery sheets ("2026 Delivery") and the Delivery Log. GPS-HRF-720-009 Authorization
Register: Task Catalogue and Authorization Register. A file may hold either or both.

Sheets are found by name and columns by their header text. Rows are matched by their
permanent IDs (E001, TR-01, T01). Only the sheets present change and nothing is deleted;
a blank Live Assessment cell never erases a recorded status. Preview runs the whole
import inside a transaction that is rolled back.

Rev 01 §4: "Closed" is verified competence. A Closed cell without a training record
date is imported as verified with its source (the assessment snapshot) and shows as
"evidence date needed"; no refresher runs until a date is recorded. "N/A" without a
reason is recorded with a note that the reason is still to be given.
"""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from apps.accounts.capabilities import Capability
from apps.accounts.models import JobRole
from apps.core.numbering import next_reference
from .constants import (
    Category, CompetenceState, CriticalResult, Decision, EventKind, Level, Rating, RosterStatus, SessionStatus,
    Verification,
)
from .models import (
    AuthorizationEvent, AuthorizationTask, CompetenceEvent, CompetenceRecord, CompetenceRequirement, Employee,
    RoleRequirement, TaskAuthorization, TrainingSession, WorkerApplicability,
)
from .services import TrainingPermissionError, TrainingServiceError, authorization_status

DOCUMENT_NUMBER = 'GPS-HRF-720-004'
MONTHS = ['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY', 'AUGUST', 'SEPTEMBER', 'OCTOBER',
          'NOVEMBER', 'DECEMBER']
PLAN_STATUS = {'not scheduled': SessionStatus.NOT_SCHEDULED, 'planned': SessionStatus.PLANNED,
               'in progress': SessionStatus.IN_PROGRESS, 'completed': SessionStatus.HELD,
               'deferred': SessionStatus.DEFERRED, 'cancelled': SessionStatus.CANCELLED}
LIVE_TOTALS = {'gaps', 'closed', 'n/a', 'unassessed m/a', 'unassessed', 'conditional blanks'}


class WorkbookError(TrainingServiceError):
    pass


class _DryRun(Exception):
    pass


# ── Small readers ───────────────────────────────────────────────────────────────

def norm(value) -> str:
    text = str(value if value is not None else '').replace('—', '-').replace('–', '-').replace('&', 'and')
    return ' '.join(text.lower().split())


def text(value) -> str:
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        return value.date().isoformat()
    return ' '.join(str(value).split())


def to_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    t = text(value)
    if not t:
        return None
    for pattern, order in ((r'^(\d{4})-(\d{1,2})-(\d{1,2})', 'ymd'), (r'^(\d{1,2})[./-](\d{1,2})[./-](\d{4})', 'dmy')):
        if m := re.match(pattern, t):
            y, mo, d = (m.group(1), m.group(2), m.group(3)) if order == 'ymd' else (m.group(3), m.group(2), m.group(1))
            try:
                return date(int(y), int(mo), int(d))
            except ValueError:
                return None
    return None


def to_int(value):
    try:
        return int(Decimal(str(value))) if text(value) != '' else None
    except (InvalidOperation, ValueError):
        return None


def to_decimal(value):
    try:
        return Decimal(str(value)).quantize(Decimal('0.01')) if text(value) != '' else None
    except (InvalidOperation, ValueError):
        return None


def header_row(ws, first: str, max_row: int = 8):
    """(row number, [normalized header texts]) of the row whose first cell reads ``first``."""
    for r, row in enumerate(ws.iter_rows(min_row=1, max_row=max_row, values_only=True), start=1):
        if row and norm(row[0]) == norm(first):
            return r, [norm(v) for v in row]
    return None, []


def rows(ws, first: str):
    """Data rows under the header, as dicts keyed by normalized header; blank rows are skipped."""
    r, headers = header_row(ws, first)
    if r is None:
        return []
    out = []
    for i, row in enumerate(ws.iter_rows(min_row=r + 1, values_only=True), start=r + 1):
        if not row or all(text(v) == '' for v in row):
            continue
        out.append(({h: row[j] if j < len(row) else None for j, h in enumerate(headers) if h}, i))
    return out


def sheet(wb, name: str):
    return next((ws for ws in wb.worksheets if norm(ws.title) == norm(name)), None)


# ── Import ──────────────────────────────────────────────────────────────────────

class Result:
    def __init__(self):
        self.parts: dict[str, dict] = {}
        self.changes: list[dict] = []
        self.messages: list[str] = []

    def count(self, part: str, label: str, outcome: str, ref: str = '', detail: str = ''):
        p = self.parts.setdefault(part, {'key': part, 'label': label, 'new': 0, 'changed': 0, 'unchanged': 0})
        p[outcome] += 1
        if outcome != 'unchanged' and len(self.changes) < 400:
            self.changes.append({'part': label, 'ref': ref, 'outcome': outcome, 'detail': detail})

    def as_dict(self, applied: bool, file_name: str) -> dict:
        return {'applied': applied, 'file_name': file_name, 'parts': list(self.parts.values()),
                'changes': self.changes, 'messages': self.messages,
                'total_changes': sum(p['new'] + p['changed'] for p in self.parts.values())}


def _set(obj, values: dict) -> list[str]:
    """Assign values; return the fields that changed."""
    changed = []
    for field, value in values.items():
        if getattr(obj, field) != value:
            setattr(obj, field, value)
            changed.append(field)
    return changed


def load(file):
    try:
        return load_workbook(file, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise WorkbookError('This is not an Excel workbook (.xlsx).') from exc


def import_workbook(*, organization_id, file, by, apply: bool) -> dict:
    if not by.has_capability(Capability.OHS_MANAGE):
        raise TrainingPermissionError('Only the HSE Manager imports the training workbooks.')
    wb = load(file)
    names = {norm(ws.title) for ws in wb.worksheets}
    known = {'employees', 'catalogue', 'role matrix', 'live assessment', 'training records', 'plan register',
             'delivery log', 'authorization register', 'task catalogue'}
    if not names & known and not any(re.match(r'^\d{4} delivery$', n) for n in names):
        raise WorkbookError('No GPS-HRF-720-004 or GPS-HRF-720-009 sheets were found in this workbook.')
    result = Result()
    try:
        with transaction.atomic():
            _Importer(organization_id, wb, by, result).run()
            if not apply:
                raise _DryRun
    except _DryRun:
        pass
    return result.as_dict(apply, getattr(file, 'name', ''))


class _Importer:
    def __init__(self, organization_id, wb, by, result: Result):
        self.org, self.wb, self.by, self.r = organization_id, wb, by, result

    # helpers
    def roles(self):
        return {norm(j.name): j for j in JobRole.objects.filter(organization_id=self.org)}

    def role(self, name: str):
        if not text(name):
            return None
        roles = self.roles()
        if norm(name) in roles:
            return roles[norm(name)]
        code = slugify(name)[:50] or 'role'
        base, n = code, 2
        while JobRole.objects.filter(organization_id=self.org, code=code).exists():
            code, n = f'{base[:46]}-{n}', n + 1
        role = JobRole.objects.create(organization_id=self.org, name=text(name), code=code)
        self.r.count('job_roles', 'Job roles', 'new', text(name), 'Added from the workbook')
        return role

    def requirements(self):
        return {r.code: r for r in CompetenceRequirement.objects.filter(organization_id=self.org) if r.code}

    def employees(self):
        return {e.employee_id: e for e in Employee.objects.filter(organization_id=self.org)}

    def event(self, record, summary):
        CompetenceEvent.objects.create(organization_id=self.org, record=record, kind=EventKind.IMPORTED,
                                       summary=summary, actor=self.by)

    def run(self):
        wb = self.wb
        self.snapshot = self.snapshot_date()
        # Competency names the file's own assessment and plan use (see catalogue()).
        self.names_in_use = set()
        if ws := sheet(wb, 'Live Assessment'):
            self.names_in_use |= {h for h in header_row(ws, 'Employee ID')[1][3:] if h}
        if ws := sheet(wb, 'Plan Register'):
            self.names_in_use |= {norm(row.get('training topic')) for row, _ in rows(ws, 'ID')}
        if sheet(wb, 'Cover Page'):
            self.cover()
        if ws := sheet(wb, 'Catalogue'):
            self.catalogue(ws)
        if ws := sheet(wb, 'Employees'):
            self.employees_sheet(ws)
        if ws := sheet(wb, 'Role Matrix'):
            self.role_matrix(ws)
        if ws := sheet(wb, 'Training Records'):
            self.training_records(ws)
        if ws := sheet(wb, 'Live Assessment'):
            self.live_assessment(ws)
        if ws := sheet(wb, 'Plan Register'):
            self.plan(ws)
        delivery_years = set()
        for ws in wb.worksheets:
            if m := re.match(r'^(\d{4}) delivery$', norm(ws.title)):
                delivery_years.add(int(m.group(1)))
                self.year_delivery(ws, int(m.group(1)))
        if ws := sheet(wb, 'Delivery Log'):
            self.delivery_log(ws, delivery_years)
        if ws := sheet(wb, 'Task Catalogue'):
            self.task_catalogue(ws)
        if ws := sheet(wb, 'Authorization Register'):
            self.authorizations(ws)

    def snapshot_date(self):
        ws = sheet(self.wb, 'Assessment Archive')
        dates = [to_date(row.get('snapshot date')) for row, _ in rows(ws, 'Assessment year')] if ws else []
        dates = [d for d in dates if d]
        return max(dates) if dates else None

    # Cover → document control
    def cover(self):
        from apps.context import control as document_control
        from apps.context.constants import Register
        cover = document_control.read_cover(self.wb)
        data = {k: v for k, v in cover.items() if k in document_control.FIELDS + ['revisions']}
        number = data.get('document_number', '')
        if number and not number.upper().startswith('GPS-'):
            data['document_number'] = f'GPS-{number}'
        if not data:
            return
        from apps.context.models import RegisterControl
        current = RegisterControl.objects.filter(organization_id=self.org, register=Register.TRAINING).first()
        new_rev, old_rev = document_control._rev(data.get('revision')), document_control._rev(current.revision if current else None)
        if current and new_rev is not None and old_rev is not None and new_rev < old_rev:
            self.r.messages.append(f'Cover: this file is revision {data["revision"]}; the app holds revision '
                                   f'{current.revision}. Document control is kept as it is.')
            return
        control, changes = document_control.save_control(organization_id=self.org, register=Register.TRAINING,
                                                         data=data, by=self.by, note='Workbook import, cover page')
        outcome = 'new' if current is None else ('changed' if changes else 'unchanged')
        self.r.count('cover', 'Document control', outcome, control.document_number,
                     ', '.join(changes) if changes else 'Read from the cover page')
        if control.approved_by_name and not control.approved_on:
            self.r.messages.append(f'Cover: approved by {control.approved_by_name}, but no approval date is given. '
                                   'Record it in the document control line of the training page when known.')

    # Catalogue
    def catalogue(self, ws):
        categories = {norm(label): value for value, label in Category.choices}
        for row, n in rows(ws, 'ID'):
            code = text(row.get('id')).upper()
            name = text(row.get('competency'))
            if not code or not name:
                continue
            basis = text(row.get('basis / approval'))
            values = {
                'name': name, 'category': categories.get(norm(row.get('category')), Category.GENERAL),
                'critical': norm(row.get('critical?')) in ('yes', 'y', 'true'),
                'validity_months': to_int(row.get('refresher months')),
                'criteria': text(row.get('verification criteria')), 'basis': basis,
                'in_programme': not norm(basis).startswith('excluded'), 'is_active': True,
            }
            req = CompetenceRequirement.objects.filter(organization_id=self.org, code=code).first()
            clash = CompetenceRequirement.objects.filter(organization_id=self.org, name__iexact=name) \
                .exclude(code=code).first()
            if clash:
                self.r.messages.append(f'Catalogue row {n}: "{name}" is already {clash.code or "an unnumbered competency"}; '
                                       f'{code} was not imported.')
                continue
            if req is None:
                CompetenceRequirement.objects.create(organization_id=self.org, code=code, created_by=self.by, **values)
                self.r.count('catalogue', 'Competencies', 'new', code, name)
            else:
                # A competency renamed in the app keeps its name when the file's Live Assessment or
                # Plan Register already uses that name and the Catalogue sheet still has the old one.
                if norm(req.name) != norm(name) and norm(req.name) in self.names_in_use \
                        and norm(name) not in self.names_in_use:
                    self.r.messages.append(f'Catalogue {code}: the sheet says "{name}", but the app and this file\'s '
                                           f'assessment and plan use "{req.name}". Kept "{req.name}".')
                    values['name'] = req.name
                changed = _set(req, values)
                if changed:
                    req.save()
                self.r.count('catalogue', 'Competencies', 'changed' if changed else 'unchanged', code, ', '.join(changed))

    # Employees
    def employees_sheet(self, ws):
        for row, n in rows(ws, 'Employee ID'):
            eid = text(row.get('employee id')).upper()
            name = text(row.get('name'))
            if not eid or not name:
                continue
            values = {
                'name': name, 'job_role': self.role(row.get('current role')),
                'previous_role': text(row.get('previous role')),
                'roster_status': RosterStatus.INACTIVE if norm(row.get('roster status')) == 'inactive' else RosterStatus.ACTIVE,
                'duties_location': text(row.get('additional duties / location')),
            }
            e = Employee.objects.filter(organization_id=self.org, employee_id=eid).first()
            if e is None:
                Employee.objects.create(organization_id=self.org, employee_id=eid, **values)
                self.r.count('employees', 'Employees', 'new', eid, name)
                continue
            if not same_name(e.name, name):
                self.r.messages.append(f'Employees: {eid} is "{e.name}" in the app and "{name}" in the file; the name was updated.')
            changed = _set(e, values)
            if changed:
                e.save()
                if 'job_role' in changed and e.user_id:
                    from apps.accounts.services import AccessService, AccessServiceError
                    try:
                        AccessService.assign_job_role(user=e.user, job_role=e.job_role,
                                                      effective_from=timezone.localdate(), assigned_by=self.by)
                    except AccessServiceError as exc:
                        self.r.messages.append(f'Employees: {eid} login job role not changed: {exc}')
            self.r.count('employees', 'Employees', 'changed' if changed else 'unchanged', eid, ', '.join(changed))

    # Role matrix
    def role_matrix(self, ws):
        r, headers = header_row(ws, 'ID')
        if r is None:
            return
        role_cols = [(j, h) for j, h in enumerate(headers) if h and h not in ('id', 'competency')]
        raw = next(ws.iter_rows(min_row=r, max_row=r, values_only=True))
        roles = {j: self.role(raw[j]) for j, _ in role_cols}
        reqs = self.requirements()
        for row, n in rows(ws, 'ID'):
            code = text(row.get('id')).upper()
            req = reqs.get(code)
            if req is None:
                if code:
                    self.r.messages.append(f'Role Matrix: {code} is not in the catalogue; its row was skipped.')
                continue
            values = list(ws.iter_rows(min_row=n, max_row=n, values_only=True))[0]
            wanted = {}
            for j, _ in role_cols:
                level = text(values[j] if j < len(values) else '').upper()
                if level in Level.values:
                    wanted[roles[j].id] = level
                elif level not in ('', 'N/A', 'NA'):
                    self.r.messages.append(f'Role Matrix {code}: "{level}" is not M, C, A or N/A; read as N/A.')
            current = {x.job_role_id: x.level for x in RoleRequirement.objects.filter(requirement=req)}
            if current == wanted:
                self.r.count('role_matrix', 'Role matrix rows', 'unchanged', code)
                continue
            RoleRequirement.objects.filter(requirement=req).exclude(job_role_id__in=list(wanted)).delete()
            for role_id, level in wanted.items():
                RoleRequirement.objects.update_or_create(requirement=req, job_role_id=role_id,
                                                         defaults={'organization_id': self.org, 'level': level})
            self.r.count('role_matrix', 'Role matrix rows', 'changed' if current else 'new', code,
                         f'{len(wanted)} roles')

    # Training records (before the live assessment, which is the current status)
    def training_records(self, ws):
        reqs, people = self.requirements(), self.employees()
        for row, n in rows(ws, 'Record ID'):
            ref = text(row.get('record id')).upper()
            e, req = people.get(text(row.get('employee id')).upper()), reqs.get(text(row.get('competency id')).upper())
            if e is None or req is None:
                if text(row.get('employee id')) or text(row.get('competency id')):
                    self.r.messages.append(f'Training Records row {n}: unknown employee or competency; skipped.')
                continue
            result = norm(row.get('result'))
            values = {
                'completed_on': to_date(row.get('training date')), 'provider': text(row.get('provider / method')),
                'evidence_reference': text(row.get('certificate / evidence')),
                'assessment_method': text(row.get('assessment method'))[:60],
                'assessed_on': to_date(row.get('effectiveness review date')),
                'assessor_name': text(row.get('assessor')), 'gap_action': text(row.get('follow-up action')),
                'workbook_ref': ref,
            }
            expiry = to_date(row.get('expiry date'))
            record = CompetenceRecord.objects.filter(employee=e, requirement=req).first()
            created = record is None
            record = record or CompetenceRecord(organization_id=self.org, employee=e, requirement=req)
            if result == 'competent':
                values['competence_state'] = CompetenceState.VERIFIED
            elif result == 'not competent':
                values['competence_state'] = CompetenceState.GAP
            changed = _set(record, values)
            months = req.validity_months
            start = max([d for d in (record.completed_on, record.assessed_on) if d], default=None)
            valid = expiry or (add_months(start, months) if months and start else None)
            changed += _set(record, {'valid_until': valid})
            if changed or created:
                record.updated_by = self.by
                record.save()
                self.event(record, f'Training record {ref} imported ({text(row.get("result")) or "no result"}).')
            self.r.count('records', 'Training records', 'new' if created else ('changed' if changed else 'unchanged'),
                         ref, f'{e.employee_id} {req.code}')

    # Live assessment
    def live_assessment(self, ws):
        r, headers = header_row(ws, 'Employee ID')
        if r is None:
            return
        by_name = {norm(q.name): q for q in CompetenceRequirement.objects.filter(organization_id=self.org)}
        columns = []
        for j, h in enumerate(headers[3:], start=3):
            if not h:
                continue
            if h in by_name:
                columns.append((j, by_name[h]))
            elif h not in LIVE_TOTALS:
                self.r.messages.append(f'Live Assessment: column "{h}" matches no competency; ignored.')
        when = self.snapshot
        source = f'{DOCUMENT_NUMBER} Live Assessment' + (f', snapshot {when:%d-%m-%Y}' if when else '')
        people = self.employees()
        levels = {(x.job_role_id, x.requirement_id): x.level
                  for x in RoleRequirement.objects.filter(organization_id=self.org)}
        na_without_reason, conflicts = 0, []
        for row in ws.iter_rows(min_row=r + 1, values_only=True):
            e = people.get(text(row[0]).upper()) if row and row[0] else None
            if e is None:
                if row and text(row[0]):
                    self.r.messages.append(f'Live Assessment: {text(row[0])} is not on the employee register; skipped.')
                continue
            for j, req in columns:
                value = norm(row[j] if j < len(row) else '')
                if value == '':
                    continue
                ref = f'{e.employee_id} {req.code}'
                level = levels.get((e.job_role_id, req.id))
                override = WorkerApplicability.objects.filter(employee=e, requirement=req).first()
                record = CompetenceRecord.objects.filter(employee=e, requirement=req).first()
                if value == 'n/a':
                    if level is None and (override is None or override.applies == WorkerApplicability.NOT_APPLICABLE):
                        self.r.count('live', 'Assessment cells', 'unchanged', ref)
                        continue
                    if override and override.applies == WorkerApplicability.NOT_APPLICABLE:
                        self.r.count('live', 'Assessment cells', 'unchanged', ref)
                        continue
                    WorkerApplicability.objects.update_or_create(
                        employee=e, requirement=req, defaults={
                            'organization_id': self.org, 'applies': WorkerApplicability.NOT_APPLICABLE, 'set_by': self.by,
                            'reason': f'N/A in {source}; reason to be recorded'})
                    na_without_reason += 1
                    self.r.count('live', 'Assessment cells', 'changed', ref, 'N/A')
                    continue
                if value not in ('closed', 'gap'):
                    self.r.messages.append(f'Live Assessment {ref}: "{text(row[j])}" is not Gap, Closed or N/A; skipped.')
                    continue
                state = CompetenceState.VERIFIED if value == 'closed' else CompetenceState.GAP
                if level is None and not (override and override.applies == WorkerApplicability.APPLIES):
                    conflicts.append(f'{ref} ({text(row[j])})')
                touched = False
                # Assessed for a conditional requirement = the activity is assigned; a status replaces an N/A.
                if level == Level.CONDITIONAL and (override is None or override.applies != WorkerApplicability.APPLIES):
                    WorkerApplicability.objects.update_or_create(
                        employee=e, requirement=req, defaults={
                            'organization_id': self.org, 'applies': WorkerApplicability.APPLIES, 'set_by': self.by,
                            'reason': f'Assigned: assessed in {source}'})
                    touched = True
                elif level is not None and override and override.applies == WorkerApplicability.NOT_APPLICABLE:
                    override.delete()
                    touched = True
                current = record.competence_state if record else CompetenceState.NOT_ASSESSED
                same = current == state or (state == CompetenceState.GAP and current == CompetenceState.SUPERVISED)
                if not same:
                    record = record or CompetenceRecord(organization_id=self.org, employee=e, requirement=req)
                    record.competence_state, record.source, record.updated_by = state, source, self.by
                    record.save()
                    self.event(record, f'{"Closed (verified)" if state == CompetenceState.VERIFIED else "Gap"} '
                                       f'from {source}.')
                    touched = True
                self.r.count('live', 'Assessment cells', 'changed' if touched else 'unchanged', ref,
                             text(row[j]) if touched else '')
        if conflicts:
            self.r.messages.append(f'Live Assessment: {len(conflicts)} cells are assessed where the Role Matrix says N/A: '
                                   + ', '.join(conflicts) + '. They are kept as recorded but not counted until the role '
                                   'matrix, or an assignment on the employee, says they apply.')
        if na_without_reason:
            self.r.messages.append(f'Live Assessment: {na_without_reason} N/A entries against a role requirement have no '
                                   'reason in the workbook. Each is recorded as "reason to be recorded" (HSP-720 §12).')

    # Plan register
    def plan(self, ws):
        reqs = self.requirements()
        for row, n in rows(ws, 'ID'):
            title = text(row.get('training topic'))
            year = to_int(row.get('programme year'))
            if not title or not year:
                continue
            ref = text(row.get('id')).upper()
            req = reqs.get(ref)
            if ref and req is None:
                self.r.messages.append(f'Plan Register {year} {ref} "{title}": {ref} is not in the catalogue; '
                                       'planned without a competency link.')
            elif req is not None and norm(req.name) != norm(title):
                self.r.messages.append(f'Plan Register {year} {ref} "{title}": the catalogue\'s {ref} is "{req.name}"; '
                                       'planned under its own topic without a competency link.')
                req = None
            status = PLAN_STATUS.get(norm(row.get('status')), SessionStatus.PLANNED)
            planned = to_date(row.get('planned date'))
            if status in (SessionStatus.PLANNED, SessionStatus.IN_PROGRESS) and not planned:
                status = SessionStatus.NOT_SCHEDULED
            values = {
                'title': title, 'plan_ref': ref, 'programme_year': year, 'baseline_gaps': to_int(row.get('baseline gaps')),
                'target_group': text(row.get('target group / participants')), 'trainer_name': text(row.get('facilitator')),
                'planned_date': planned, 'budget': to_decimal(row.get('budget ghs')),
                'evidence': text(row.get('evidence / effectiveness')), 'actual_date': to_date(row.get('actual date')),
                'status': status,
            }
            self.session('plan', 'Plan rows', values, [req] if req else [], f'{year} {ref or title}')

    def session(self, part, label, values, requirements, ref, match_title_only=False):
        qs = TrainingSession.objects.filter(organization_id=self.org, programme_year=values['programme_year'])
        if values.get('plan_ref') and not match_title_only:
            qs = qs.filter(plan_ref=values['plan_ref'])
        candidates = [s for s in qs if norm(s.title) == norm(values['title'])]
        if values.get('date_is_month') and len(candidates) > 1:
            candidates = [s for s in candidates if s.planned_date == values.get('planned_date')] or candidates
        s = candidates[0] if candidates else None
        if s is None:
            s = TrainingSession.objects.create(
                organization_id=self.org, created_by=self.by,
                reference_number=next_reference(TrainingSession, self.org, 'TRN'), **values)
            if requirements:
                s.requirements.set(requirements)
            self.r.count(part, label, 'new', ref, values['title'])
            return s
        if s.status in (SessionStatus.HELD, SessionStatus.CANCELLED) and values.get('status') != s.status:
            self.r.messages.append(f'{label} {ref}: {s.reference_number} is {s.get_status_display().lower()} in the app; '
                                   f'the file says {SessionStatus(values["status"]).label}. Kept as it is.')
            values = {k: v for k, v in values.items() if k not in ('status', 'actual_date')}
        changed = _set(s, values)
        if changed:
            s.save()
        if requirements and not s.requirements.exists():
            s.requirements.set(requirements)
            changed.append('competency')
        self.r.count(part, label, 'changed' if changed else 'unchanged', ref, ', '.join(changed))
        return s

    def year_delivery(self, ws, year):
        for row, n in rows(ws, 'Month'):
            title = text(row.get('topic'))
            month = norm(row.get('month')).upper()
            if not title or month not in MONTHS:
                continue
            day = date(year, MONTHS.index(month) + 1, 1)
            status = PLAN_STATUS.get(norm(row.get('status')), SessionStatus.PLANNED)
            values = {
                'title': title, 'programme_year': year, 'planned_date': day, 'date_is_month': True,
                'expected_attendance': to_int(row.get('expected attendance')),
                'actual_attendance': to_int(row.get('actual attendance')),
                'evidence': text(row.get('evidence')), 'status': status,
                'actual_date': day if status == SessionStatus.HELD else None,
            }
            if status == SessionStatus.HELD and values['actual_attendance'] in (0, None):
                self.r.messages.append(f'{year} Delivery {month.title()} "{title}": completed with '
                                       f'{values["actual_attendance"] if values["actual_attendance"] is not None else "no"} '
                                       'recorded attendance. Imported as written; check the attendance record.')
            self.session('delivery', 'Delivery rows', values, [], f'{year} {month.title()} {title}', match_title_only=True)

    def delivery_log(self, ws, skip_years):
        for row, n in rows(ws, 'Programme year'):
            year, title = to_int(row.get('programme year')), text(row.get('training topic'))
            if not year or not title or year in skip_years:
                continue
            notes = text(row.get('source period / notes'))
            delivered = to_date(row.get('date delivered'))
            month_only = False
            if not delivered and (m := re.match(r'^([A-Za-z]+)\s+(\d{4})', notes)) and m.group(1).upper() in MONTHS:
                delivered, month_only = date(int(m.group(2)), MONTHS.index(m.group(1).upper()) + 1, 1), True
            status = PLAN_STATUS.get(norm(row.get('status')), SessionStatus.HELD)
            values = {
                'title': title, 'programme_year': year, 'plan_ref': text(row.get('plan competency id')).upper(),
                'expected_attendance': to_int(row.get('expected attendance')),
                'actual_attendance': to_int(row.get('actual attendance')),
                'evidence': text(row.get('evidence reference')), 'status': status,
            }
            if text(row.get('provider')):
                values['trainer_name'] = text(row.get('provider'))
            if month_only:
                values.update(planned_date=delivered, date_is_month=True,
                              actual_date=delivered if status == SessionStatus.HELD else None)
            elif delivered:
                values.update(actual_date=delivered, date_is_month=False)
            s = self.session('delivery', 'Delivery rows', values, [], f'{year} {title}',
                             match_title_only=not values['plan_ref'])
            if s.planned_date is None and delivered:
                s.planned_date = delivered
                s.save(update_fields=['planned_date'])

    # 720-009
    def task_catalogue(self, ws):
        for row, n in rows(ws, 'Code'):
            code, task = text(row.get('code')).upper(), text(row.get('task'))
            if not code or not task:
                continue
            values = {'task': task, 'technical_criteria': text(row.get('technical criteria')),
                      'critical_criteria': text(row.get('critical criteria')), 'is_active': True}
            t = AuthorizationTask.objects.filter(organization_id=self.org, code=code).first()
            if t is None:
                AuthorizationTask.objects.create(organization_id=self.org, code=code, **values)
                self.r.count('tasks', 'Authorization tasks', 'new', code, task)
            else:
                changed = _set(t, values)
                if changed:
                    t.save()
                self.r.count('tasks', 'Authorization tasks', 'changed' if changed else 'unchanged', code, ', '.join(changed))

    def authorizations(self, ws):
        people = self.employees()
        tasks = {t.code: t for t in AuthorizationTask.objects.filter(organization_id=self.org)}
        choice = lambda value, choices: next((v for v in choices if norm(v) == norm(value)), '')  # noqa: E731
        for row, n in rows(ws, 'Employee ID'):
            e, t = people.get(text(row.get('employee id')).upper()), tasks.get(text(row.get('task code')).upper())
            if e is None or t is None:
                if text(row.get('employee id')):
                    self.r.messages.append(f'Authorization Register row {n}: unknown employee or task; skipped.')
                continue
            scope = text(row.get('scope / model / limits'))
            if not scope:
                self.r.messages.append(f'Authorization Register row {n}: no scope; skipped.')
                continue
            rating = text(row.get('rating')).upper()
            values = {
                'scope': scope, 'assessment_ref': text(row.get('assessment ref')),
                'assessment_date': to_date(row.get('assessment date')), 'assessor': text(row.get('assessor')),
                'rating': rating if rating in Rating.values else '',
                'critical_result': choice(row.get('critical criteria'), CriticalResult.values),
                'hse_verification': choice(row.get('hse verification'), Verification.values),
                'hse_reviewer': text(row.get('hse reviewer')), 'hse_date': to_date(row.get('hse date')),
                'decision': choice(row.get('operations decision'), Decision.values) or Decision.PENDING,
                'approver': text(row.get('operations approver')),
                'authorization_date': to_date(row.get('authorization date')),
                'authorization_ref': text(row.get('authorization ref')),
                'reassessment_due': to_date(row.get('risk reassessment due')),
                'annual_review_due': to_date(row.get('annual review due')),
                'credential_expiry': to_date(row.get('credential expiry (if applicable)')),
                'evidence_ref': text(row.get('evidence ref')),
                'restrictions': text(row.get('supervision / restrictions')),
                'is_superseded': norm(row.get('record state')) == 'superseded',
            }
            existing = TaskAuthorization.objects.filter(
                employee=e, task=t, scope__iexact=scope, assessment_ref=values['assessment_ref'],
                authorization_ref=values['authorization_ref']).first()
            ref = f'{e.employee_id} {t.code}'
            if existing is None:
                a = TaskAuthorization.objects.create(organization_id=self.org, employee=e, task=t, created_by=self.by,
                                                     **values)
                AuthorizationEvent.objects.create(organization_id=self.org, authorization=a, kind='imported',
                                                  summary=f'Imported from the Authorization Register (row {n}).',
                                                  actor=self.by)
                self.r.count('authorizations', 'Authorization rows', 'new', ref, scope)
            else:
                changed = _set(existing, values)
                if changed:
                    existing.save()
                    AuthorizationEvent.objects.create(organization_id=self.org, authorization=existing, kind='imported',
                                                      summary='Updated from the Authorization Register: '
                                                              + ', '.join(changed) + '.', actor=self.by)
                self.r.count('authorizations', 'Authorization rows', 'changed' if changed else 'unchanged', ref,
                             ', '.join(changed))


def add_months(day, months):
    from .services import add_months as _add
    return _add(day, months)


def same_name(a: str, b: str) -> bool:
    return norm(a) == norm(b)


# ── Export ──────────────────────────────────────────────────────────────────────

TITLE = Font(bold=True, size=13)
HEAD = Font(bold=True)
HEAD_FILL = PatternFill('solid', fgColor='D9D9D9')
WRAP = Alignment(wrap_text=True, vertical='top')


def _sheet(wb, title, heading, note, headers, widths):
    ws = wb.create_sheet(title)
    ws.append([f'GPS | {heading}'])
    ws['A1'].font = TITLE
    ws.append([note] if note else [None])
    ws.append(headers)
    for j, (h, w) in enumerate(zip(headers, widths), start=1):
        c = ws.cell(row=3, column=j)
        c.font, c.fill, c.alignment = HEAD, HEAD_FILL, WRAP
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = 'A4'
    return ws


def _list(ws, values: list[str], cells: str):
    dv = DataValidation(type='list', formula1='"' + ','.join(values) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(cells)


def _put(ws, values):
    ws.append(values)
    for c in ws[ws.max_row]:
        c.alignment = WRAP
        if isinstance(c.value, date):
            c.number_format = 'DD-MM-YYYY'


def export_720_004(organization_id) -> bytes:
    from apps.context.constants import Register
    from apps.context.models import RegisterControl
    from .services import _grid
    wb = Workbook()
    wb.remove(wb.active)
    today = timezone.localdate()

    control = RegisterControl.objects.filter(organization_id=organization_id, register=Register.TRAINING).first()
    ws = wb.create_sheet('Cover Page')
    number = control.document_number if control else DOCUMENT_NUMBER
    ws.append([f'DOCUMENT NUMBER: {number}'])
    ws.append(['DOCUMENT TYPE: TEMPLATE'])
    from apps.context.constants import ControlStatus
    revision = int(control.revision) if control and control.revision.isdigit() else (control.revision if control else 0)
    approved = ' | Approved' if control and control.status == ControlStatus.APPROVED else ''
    ws.append([f'Revision: {revision}{approved}',
               f'Prepared By: {control.prepared_by if control else ""}', f'Checked By: {control.checked_by if control else ""}',
               f'Approved by: {control.approved_by_name if control else ""}'])
    ws.append([f'Revision Date: {control.revision_date:%d.%m.%Y}' if control and control.revision_date else 'Revision Date:'])
    approval = (f'Approval Date: {control.approved_on:%d.%m.%Y}' if control and control.approved_on
                else (control.approval_note if control and control.approval_note else None))
    functions = [f'Function: {v}' if v else None for v in (
        (control.prepared_function, control.checked_function, control.approver_function) if control else ('', '', ''))]
    ws.append([approval] + functions)
    ws['A1'].font = TITLE
    for col in 'ABCD':
        ws.column_dimensions[col].width = 34

    employees = list(Employee.objects.filter(organization_id=organization_id).select_related('job_role'))
    ws = _sheet(wb, 'Employees', 'Employee register', None,
                ['Employee ID', 'Name', 'Current role', 'Previous role', 'Roster status', 'Additional duties / location'],
                [12, 26, 30, 28, 14, 30])
    for e in employees:
        _put(ws, [e.employee_id, e.name, e.job_role.name if e.job_role else '', e.previous_role,
                  e.get_roster_status_display(), e.duties_location or None])
    _list(ws, ['Active', 'Inactive'], f'E4:E{max(ws.max_row, 4) + 50}')

    reqs = list(CompetenceRequirement.objects.filter(organization_id=organization_id, is_active=True).exclude(code=''))
    ws = _sheet(wb, 'Catalogue', 'Competency catalogue', None,
                ['ID', 'Competency', 'Category', 'Critical?', 'Refresher months', 'Verification criteria', 'Basis / approval'],
                [9, 42, 14, 10, 11, 48, 28])
    for q in reqs:
        _put(ws, [q.code, q.name, q.get_category_display(), 'Yes' if q.critical else 'No',
                  q.validity_months if q.validity_months is not None else None, q.criteria or None, q.basis or None])

    roles = list(JobRole.objects.filter(organization_id=organization_id, is_active=True).order_by('name'))
    links = {(x.requirement_id, x.job_role_id): x.level for x in RoleRequirement.objects.filter(organization_id=organization_id)}
    used = {rid for (_, rid) in links}
    roles = [r for r in roles if r.id in used] or roles
    ws = _sheet(wb, 'Role Matrix', 'Role requirements', 'M = mandatory; C = conditional; A = awareness; N/A = not applicable.',
                ['ID', 'Competency'] + [r.name for r in roles], [9, 42] + [14] * len(roles))
    for q in reqs:
        _put(ws, [q.code, q.name] + [links.get((q.id, r.id), 'N/A') for r in roles])

    active = [e for e in employees if e.roster_status == RosterStatus.ACTIVE]
    _, _, cells = _grid(organization_id, today, active)
    records = {(r.employee_id, r.requirement_id): r for r in CompetenceRecord.objects.filter(organization_id=organization_id)}
    overrides = {(a.employee_id, a.requirement_id): a for a in WorkerApplicability.objects.filter(organization_id=organization_id)}
    ws = _sheet(wb, 'Live Assessment', 'Live competency assessment',
                'Gap = requirement not met; Closed = met (verified); N/A = not applicable; blank = not assessed.',
                ['Employee ID', 'Employee', 'Role'] + [q.name for q in reqs], [12, 24, 26] + [12] * len(reqs))
    for e in active:
        values = []
        for q in reqs:
            rec, ov = records.get((e.id, q.id)), overrides.get((e.id, q.id))
            if ov and ov.applies == WorkerApplicability.NOT_APPLICABLE:
                values.append('N/A')
            elif rec and rec.competence_state == CompetenceState.VERIFIED:
                values.append('Closed')
            elif rec and rec.competence_state in (CompetenceState.GAP, CompetenceState.SUPERVISED):
                values.append('Gap')
            elif links.get((q.id, e.job_role_id)) is None and not ov:
                values.append('N/A')
            else:
                values.append(None)
        _put(ws, [e.employee_id, e.name, e.job_role.name if e.job_role else ''] + values)
    if reqs:
        _list(ws, ['Gap', 'Closed', 'N/A'], f'D4:{get_column_letter(3 + len(reqs))}{max(ws.max_row, 4)}')

    ws = _sheet(wb, 'Training Records', 'Individual training and evidence records', None,
                ['Record ID', 'Employee ID', 'Competency ID', 'Training date', 'Provider / method', 'Certificate / evidence',
                 'Assessment method', 'Effectiveness review date', 'Result', 'Assessor', 'Follow-up action', 'Expiry date'],
                [10, 11, 12, 13, 22, 26, 18, 14, 18, 18, 26, 12])
    dated = [r for r in CompetenceRecord.objects.filter(organization_id=organization_id, employee__in=employees)
             .select_related('employee', 'requirement').exclude(requirement__code='')
             if r.completed_on or r.workbook_ref]
    taken = {r.workbook_ref for r in dated if r.workbook_ref}
    seq = 0
    for r in sorted(dated, key=lambda r: (r.workbook_ref or 'ZZZ', r.employee.employee_id, r.requirement.code)):
        ref = r.workbook_ref
        if not ref:
            while True:
                seq += 1
                ref = f'REC-{seq:03d}'
                if ref not in taken:
                    break
        result = {CompetenceState.VERIFIED: 'Competent', CompetenceState.GAP: 'Not competent',
                  CompetenceState.SUPERVISED: 'Not competent'}.get(r.competence_state, 'Assessment required')
        expiry = r.valid_until
        months = r.requirement.validity_months
        start = max([d for d in (r.completed_on, r.assessed_on) if d], default=None)
        if expiry and months and start and expiry == add_months(start, months):
            expiry = None  # computed from the refresher, not entered
        _put(ws, [ref, r.employee.employee_id, r.requirement.code, r.completed_on, r.provider or None,
                  r.evidence_reference or None, r.assessment_method or None, r.assessed_on, result,
                  r.assessor_name or None, r.gap_action or None, expiry])
    _list(ws, ['Competent', 'Completed', 'Assessment required', 'Not competent'], f'I4:I{max(ws.max_row, 4) + 200}')

    sessions = list(TrainingSession.objects.filter(organization_id=organization_id).order_by(
        'programme_year', 'planned_date', 'created_at'))
    label = {SessionStatus.HELD: 'Completed'}
    ws = _sheet(wb, 'Plan Register', 'Cumulative training plan register',
                'Append one row per session. Enter programme year in K; keep previous years.',
                ['ID', 'Training topic', 'Baseline gaps', 'Target group / participants', 'Facilitator', 'Planned date',
                 'Budget GHS', 'Status', 'Evidence / effectiveness', 'Actual date', 'Programme year'],
                [9, 40, 10, 32, 28, 13, 11, 14, 32, 13, 11])
    for s in sessions:
        if s.date_is_month:
            continue
        _put(ws, [s.plan_ref or None, s.title, s.baseline_gaps, s.target_group or None, s.trainer_name or None,
                  s.planned_date, float(s.budget) if s.budget is not None else None,
                  label.get(s.status, s.get_status_display()), s.evidence or None, s.actual_date, s.programme_year])
    _list(ws, ['Not scheduled', 'Planned', 'In progress', 'Completed', 'Deferred', 'Cancelled'],
          f'H4:H{max(ws.max_row, 4) + 200}')

    ws = _sheet(wb, 'Delivery Log', 'Group training delivery and evidence',
                'Append deliveries as they occur. Use Training Records for individual assessments and certificates.',
                ['Programme year', 'Plan competency ID', 'Training topic', 'Date delivered', 'Status', 'Expected attendance',
                 'Actual attendance', 'Attendance %', 'Provider', 'Evidence reference', 'Source period / notes'],
                [11, 12, 40, 13, 12, 11, 11, 11, 22, 30, 30])
    for s in sessions:
        if not (s.date_is_month or s.status == SessionStatus.HELD):
            continue
        pct = (s.actual_attendance / s.expected_attendance) if s.expected_attendance and s.actual_attendance is not None else None
        notes = f'{MONTHS[s.planned_date.month - 1]} {s.planned_date.year} (month only)' if s.date_is_month and s.planned_date else None
        _put(ws, [s.programme_year, s.plan_ref or None, s.title, None if s.date_is_month else s.actual_date,
                  label.get(s.status, s.get_status_display()), s.expected_attendance, s.actual_attendance, pct,
                  (s.trainer_name or None) if not s.date_is_month else (s.trainer_name or None), s.evidence or None, notes])
        if pct is not None:
            ws.cell(row=ws.max_row, column=8).number_format = '0%'

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def export_720_009(organization_id) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Authorization Register'
    headers = ['Employee ID', 'Employee name', 'Task code', 'Scope / model / limits', 'Assessment ref', 'Assessment date',
               'Assessor', 'Rating', 'Critical criteria', 'HSE verification', 'HSE reviewer', 'HSE date',
               'Operations decision', 'Operations approver', 'Authorization date', 'Authorization ref',
               'Risk reassessment due', 'Annual review due', 'Credential expiry (if applicable)', 'Evidence ref',
               'Supervision / restrictions', 'Record state', 'Current status']
    ws.append(headers)
    for j, h in enumerate(headers, start=1):
        c = ws.cell(row=1, column=j)
        c.font, c.fill, c.alignment = HEAD, HEAD_FILL, WRAP
        ws.column_dimensions[get_column_letter(j)].width = 16 if j not in (2, 4, 21) else 28
    ws.freeze_panes = 'A2'
    today = timezone.localdate()
    for a in TaskAuthorization.objects.filter(organization_id=organization_id).select_related('employee', 'task') \
            .order_by('employee__employee_id', 'task__code', 'created_at'):
        _put(ws, [a.employee.employee_id, a.employee.name, a.task.code, a.scope, a.assessment_ref or None,
                  a.assessment_date, a.assessor or None, (int(a.rating) if a.rating.isdigit() else a.rating) or None,
                  a.critical_result or None, a.hse_verification or None, a.hse_reviewer or None, a.hse_date, a.decision,
                  a.approver or None, a.authorization_date, a.authorization_ref or None, a.reassessment_due,
                  a.annual_review_due, a.credential_expiry, a.evidence_ref or None, a.restrictions or None,
                  'Superseded' if a.is_superseded else 'Current', authorization_status(a, today)])
    last = max(ws.max_row, 2) + 300
    tasks = list(AuthorizationTask.objects.filter(organization_id=organization_id, is_active=True))
    if tasks:
        _list(ws, [t.code for t in tasks], f'C2:C{last}')
    _list(ws, ['0', '1', '2', '3', 'NA', 'NE'], f'H2:H{last}')
    _list(ws, ['Passed', 'Failed', 'Pending', 'N/A'], f'I2:I{last}')
    _list(ws, ['Passed', 'Failed', 'Pending'], f'J2:J{last}')
    _list(ws, ['Authorized', 'Supervised only', 'Restricted', 'Pending'], f'M2:M{last}')
    _list(ws, ['Current', 'Superseded'], f'V2:V{last}')

    ts = wb.create_sheet('Task Catalogue')
    ts.append(['Code', 'Task', 'Technical criteria', 'Critical criteria'])
    for j, w in enumerate([8, 32, 60, 60], start=1):
        c = ts.cell(row=1, column=j)
        c.font, c.fill = HEAD, HEAD_FILL
        ts.column_dimensions[get_column_letter(j)].width = w
    for t in tasks:
        _put(ts, [t.code, t.task, t.technical_criteria, t.critical_criteria])
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
