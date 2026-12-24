"""
Export of the controlled training workbook GPS-HRF-720-004 Competence & Training
Management (Multi-Year), in its GPS layout, from the app's records: Cover Page,
Employees, Catalogue, Role Matrix, Live Assessment, Training Records, Plan Register and
Delivery Log. The app is the record; the workbook is produced for audits and sharing.
"""
from datetime import date
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from apps.accounts.models import JobRole
from .constants import CompetenceState, RosterStatus, SessionStatus
from .models import CompetenceRecord, CompetenceRequirement, Employee, RoleRequirement, TrainingSession, WorkerApplicability
from .services import add_months

DOCUMENT_NUMBER = 'GPS-HRF-720-004'
MONTHS = ['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY', 'AUGUST', 'SEPTEMBER', 'OCTOBER',
          'NOVEMBER', 'DECEMBER']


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
