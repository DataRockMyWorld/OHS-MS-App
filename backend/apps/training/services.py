"""
Competence, training and awareness, following GPS-HSP-720 Rev 01 and the controlled
workbook GPS-HRF-720-004.

Rules:
- Employees (E001…) are the people on the roster; a login is linked when the HSE
  Manager invites them. Requirements come from the employee's job role with the role
  matrix level: M mandatory, C conditional, A awareness; no row = not applicable.
- A conditional requirement applies only once the employee is assigned the activity
  (an "also required" applicability); until then it shows as "assign or N/A".
  Not applicable for one employee needs a reason.
- Matrix status: Closed = competence verified; Gap = unmet (supervised development
  stays a Gap until verified); blank = not assessed. Verified competence past its
  refresher date is expired, an unmet requirement. Attendance never closes a gap.
- A verified record with no evidence date (the workbook's Closed) is flagged
  "evidence date needed"; no refresher runs until a date is recorded.
- Task authorization is the 720-009 register (TaskAuthorization): Operations
  authorizes after HSE verification; a decided row is never edited, a new decision
  supersedes it. The current status is computed by ``authorization_status``.
- Sessions are planned, then held (attendance per invitee) and later evaluated for
  effectiveness; each is a separate step.
- Every record change writes a CompetenceEvent; authorization changes write an
  AuthorizationEvent.
"""
import calendar
import os
import re
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.capabilities import AccessProfile, Capability
from apps.accounts.invites import InviteError, awaiting_first_login, create_invited_user, send_link, split_name
from apps.accounts.services import AccessService, AccessServiceError
from apps.core.numbering import next_reference
from .constants import (
    Attendance, AuthorizationStatus, CellStatus, CompetenceState, CriticalResult, Decision, Effectiveness, EventKind,
    EVIDENCE_MIME_TYPES, EXPIRING_SOON_DAYS, Level, MAX_EVIDENCE_BYTES, OPEN_SESSION_STATUSES, Rating, RosterStatus,
    SessionStatus, TASKS, Verification,
)
from .models import (
    AuthorizationEvent, AuthorizationTask, CompetenceEvent, CompetenceRecord, CompetenceRequirement, Employee,
    RoleRequirement, SessionAttendee, TaskAuthorization, TrainingSession, WorkerApplicability,
)


class TrainingServiceError(Exception):
    pass


class TrainingPermissionError(TrainingServiceError):
    pass


def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def _require(user, capability: str, message: str) -> None:
    if not user.has_capability(capability):
        raise TrainingPermissionError(message)


def same_person(a: str, b: str) -> bool:
    return bool(a and b) and ' '.join(a.lower().split()) == ' '.join(b.lower().split())


def _not_future(day: date | None, label: str) -> None:
    if day and day > timezone.localdate():
        raise TrainingServiceError(f'The {label} cannot be in the future.')


def _check_file(file) -> None:
    ext = os.path.splitext(file.name or '')[1].lower()
    if file.content_type not in EVIDENCE_MIME_TYPES and ext not in {'.pdf', '.jpg', '.jpeg', '.png'}:
        raise TrainingServiceError('Evidence must be a PDF or an image.')
    if file.size > MAX_EVIDENCE_BYTES:
        raise TrainingServiceError(f'Evidence must be {MAX_EVIDENCE_BYTES // (1024 * 1024)} MB or smaller.')


def roster(organization_id):
    """Active employees, in ID order."""
    return Employee.objects.filter(organization_id=organization_id, roster_status=RosterStatus.ACTIVE) \
        .select_related('job_role', 'user')


def employee_for_user(user) -> Employee | None:
    return Employee.objects.filter(user=user).select_related('job_role').first()


# ── Requirements and applicability ───────────────────────────────────────────────

class RequirementService:

    @staticmethod
    @transaction.atomic
    def save(*, organization_id, data: dict, by, requirement: CompetenceRequirement | None = None) -> CompetenceRequirement:
        """A competency and its role matrix levels (``levels``: {job_role: 'M'|'C'|'A'}; missing = N/A)."""
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager maintains the competency catalogue.')
        data = dict(data)
        levels = data.pop('levels', None)
        name = data.get('name', requirement.name if requirement else '').strip()
        if not name:
            raise TrainingServiceError('Name the competency.')
        data['name'] = name
        clash = CompetenceRequirement.objects.filter(organization_id=organization_id, name__iexact=name)
        code = data.get('code', requirement.code if requirement else '').strip().upper()
        data['code'] = code
        code_clash = CompetenceRequirement.objects.filter(organization_id=organization_id, code=code) if code else None
        if requirement:
            clash = clash.exclude(pk=requirement.pk)
            code_clash = code_clash.exclude(pk=requirement.pk) if code_clash is not None else None
        if clash.exists():
            raise TrainingServiceError('A competency with that name exists.')
        if code_clash is not None and code_clash.exists():
            raise TrainingServiceError(f'{code} is already used.')
        if requirement and requirement.code and code != requirement.code:
            raise TrainingServiceError('A competency ID is permanent.')
        if not code:
            used = [int(m.group(1)) for c in CompetenceRequirement.objects.filter(organization_id=organization_id)
                    .values_list('code', flat=True) if (m := re.match(r'TR-(\d+)$', c))]
            data['code'] = f'TR-{max(used, default=0) + 1:02d}'
        if requirement is None:
            requirement = CompetenceRequirement.objects.create(organization_id=organization_id, created_by=by, **data)
        else:
            for field, value in data.items():
                setattr(requirement, field, value)
            requirement.save()
        if levels is not None:
            set_levels(requirement, levels)
        return requirement


def set_levels(requirement: CompetenceRequirement, levels: dict) -> None:
    """Make the role matrix row equal ``levels`` ({JobRole: level})."""
    for role, level in levels.items():
        if role.organization_id != requirement.organization_id:
            raise TrainingServiceError('Job role not found.')
        if level not in Level.values:
            raise TrainingServiceError('Levels are M, C or A (leave a role out for N/A).')
    RoleRequirement.objects.filter(requirement=requirement).exclude(job_role__in=list(levels)).delete()
    for role, level in levels.items():
        RoleRequirement.objects.update_or_create(
            requirement=requirement, job_role=role,
            defaults={'organization_id': requirement.organization_id, 'level': level},
        )


def role_levels(organization_id) -> dict:
    """(job_role_id, requirement_id) → level, for active requirements."""
    return {(r.job_role_id, r.requirement_id): r.level
            for r in RoleRequirement.objects.filter(organization_id=organization_id, requirement__is_active=True)}


def applicability(employee: Employee, levels: dict | None = None, overrides=None) -> dict:
    """
    requirement_id → (state, reason, level) for every requirement that concerns the employee;
    state is 'required', 'conditional' (C, not yet assigned) or 'not_applicable'.
    """
    levels = role_levels(employee.organization_id) if levels is None else levels
    result = {}
    if employee.job_role_id:
        for (role_id, rid), level in levels.items():
            if role_id == employee.job_role_id:
                result[rid] = ('conditional' if level == Level.CONDITIONAL else 'required', '', level)
    if overrides is None:
        overrides = WorkerApplicability.objects.filter(employee=employee, requirement__is_active=True)
    for a in overrides:
        level = result.get(a.requirement_id, (None, None, None))[2]
        if a.applies == WorkerApplicability.APPLIES:
            result[a.requirement_id] = ('required', a.reason, level)
        else:
            result[a.requirement_id] = ('not_applicable', a.reason, level)
    return result


@dataclass
class Cell:
    status: str
    level: str | None
    competence: str | None
    compliant: bool | None
    expiring: bool
    evidence_needed: bool
    valid_until: date | None
    completed_on: date | None
    assessed_on: date | None
    restrictions: str
    reason: str

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def evaluate(requirement: CompetenceRequirement, record: CompetenceRecord | None, applies: tuple | None,
             today: date | None = None) -> Cell:
    """One matrix cell, in the workbook's terms (Closed / Gap / N/A / not assessed)."""
    today = today or timezone.localdate()
    state, reason, level = applies if applies else (None, '', None)
    competence = record.competence_state if record else CompetenceState.NOT_ASSESSED
    verified = competence == CompetenceState.VERIFIED
    evidence_needed = verified and not (record.assessed_on or record.completed_on)
    common = dict(level=level, competence=competence, valid_until=record.valid_until if record else None,
                  completed_on=record.completed_on if record else None,
                  assessed_on=record.assessed_on if record else None,
                  restrictions=record.restrictions if record else '', reason=reason)
    if state is None:
        return Cell(CellStatus.NOT_REQUIRED, compliant=None, expiring=False, evidence_needed=False, **common)
    if state == 'not_applicable':
        return Cell(CellStatus.NOT_APPLICABLE, compliant=None, expiring=False, evidence_needed=False, **common)
    if state == 'conditional':
        return Cell(CellStatus.CONDITIONAL, compliant=None, expiring=False, evidence_needed=False, **common)
    if verified and record.valid_until and record.valid_until < today:
        return Cell(CellStatus.EXPIRED, compliant=False, expiring=False, evidence_needed=evidence_needed, **common)
    if verified:
        expiring = bool(record.valid_until and record.valid_until <= today + timedelta(days=EXPIRING_SOON_DAYS))
        return Cell(CellStatus.CLOSED, compliant=True, expiring=expiring, evidence_needed=evidence_needed, **common)
    if competence in (CompetenceState.GAP, CompetenceState.SUPERVISED):
        return Cell(CellStatus.GAP, compliant=False, expiring=False, evidence_needed=False, **common)
    return Cell(CellStatus.NOT_ASSESSED, compliant=False, expiring=False, evidence_needed=False, **common)


UNMET = (CellStatus.GAP, CellStatus.EXPIRED)


def _grid(organization_id, today, employees=None):
    """(employees, requirements, {(employee_id, requirement_id): Cell}) for the active roster."""
    employees = list(employees if employees is not None else roster(organization_id))
    requirements = list(CompetenceRequirement.objects.filter(organization_id=organization_id, is_active=True))
    levels = role_levels(organization_id)
    overrides = {}
    for a in WorkerApplicability.objects.filter(employee__in=employees, requirement__is_active=True):
        overrides.setdefault(a.employee_id, []).append(a)
    records = {(r.employee_id, r.requirement_id): r
               for r in CompetenceRecord.objects.filter(employee__in=employees)}
    cells = {}
    for e in employees:
        applies = applicability(e, levels, overrides.get(e.id, []))
        for req in requirements:
            cells[(e.id, req.id)] = evaluate(req, records.get((e.id, req.id)), applies.get(req.id), today)
    return employees, requirements, cells


def matrix(organization_id, today: date | None = None) -> dict:
    """The Live Assessment: active employees (rows) × competencies (columns)."""
    today = today or timezone.localdate()
    employees, requirements, cells = _grid(organization_id, today)
    return {'employees': employees, 'requirements': requirements, 'cells': cells}


def worker_profile(employee: Employee, today: date | None = None) -> list[dict]:
    """Every competency that concerns an employee, with its cell (the Individual Profile)."""
    today = today or timezone.localdate()
    applies = applicability(employee)
    records = {r.requirement_id: r for r in CompetenceRecord.objects.filter(employee=employee)}
    requirements = CompetenceRequirement.objects.filter(pk__in=set(applies) | set(records), is_active=True)
    rows = [
        {'requirement': req, 'record': records.get(req.id), 'cell': evaluate(req, records.get(req.id), applies.get(req.id), today)}
        for req in requirements
    ]
    return [r for r in rows if r['cell'].status != CellStatus.NOT_REQUIRED or r['record']]


def gaps(organization_id, today: date | None = None) -> list[tuple]:
    """(employee, requirement, cell) for every required competency that is not met (Gap or expired)."""
    today = today or timezone.localdate()
    employees, requirements, cells = _grid(organization_id, today)
    by_id = {r.id: r for r in requirements}
    people = {e.id: e for e in employees}
    return [(people[eid], by_id[rid], cell) for (eid, rid), cell in cells.items() if cell.status in UNMET]


def summary(organization_id, today: date | None = None) -> dict:
    """Matrix counts, in the workbook dashboard's terms."""
    today = today or timezone.localdate()
    employees, requirements, cells = _grid(organization_id, today)
    critical = {r.id for r in requirements if r.critical}
    values = list(cells.items())
    count = lambda *statuses: sum(1 for _, c in values if c.status in statuses)  # noqa: E731
    return {
        'employees': len(employees),
        'gaps': count(*UNMET),
        'critical_gaps': sum(1 for (_, rid), c in values if c.status in UNMET and rid in critical),
        'expired': count(CellStatus.EXPIRED),
        'closed': count(CellStatus.CLOSED),
        'not_applicable': count(CellStatus.NOT_APPLICABLE),
        'not_assessed': count(CellStatus.NOT_ASSESSED),
        'conditional': count(CellStatus.CONDITIONAL),
        'evidence_needed': sum(1 for _, c in values if c.evidence_needed),
        'expiring': sum(1 for _, c in values if c.expiring),
    }


# ── Employees and invitations ───────────────────────────────────────────────────

def next_employee_id(organization_id) -> str:
    used = [int(m.group(1)) for e in Employee.objects.filter(organization_id=organization_id)
            .values_list('employee_id', flat=True) if (m := re.match(r'E(\d+)$', e))]
    return f'E{max(used, default=0) + 1:03d}'


class EmployeeService:

    @staticmethod
    @transaction.atomic
    def save(*, organization_id, data: dict, by, employee: Employee | None = None) -> Employee:
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers maintain the employee register.')
        data = dict(data)
        name = ' '.join(str(data.get('name', employee.name if employee else '')).split())
        if not name:
            raise TrainingServiceError('Enter the name.')
        data['name'] = name
        role = data.get('job_role', employee.job_role if employee else None)
        if role is not None and role.organization_id != organization_id:
            raise TrainingServiceError('Job role not found.')
        new_id = str(data.pop('employee_id', '') or '').strip().upper()
        if employee is None:
            new_id = new_id or next_employee_id(organization_id)
            if Employee.objects.filter(organization_id=organization_id, employee_id=new_id).exists():
                raise TrainingServiceError(f'{new_id} is already used; employee IDs are never reused.')
            employee = Employee.objects.create(organization_id=organization_id, employee_id=new_id, **data)
            return employee
        if new_id and new_id != employee.employee_id:
            raise TrainingServiceError('An employee ID is permanent.')
        role_changed = 'job_role' in data and data['job_role'] != employee.job_role
        for field, value in data.items():
            setattr(employee, field, value)
        employee.save()
        if role_changed and employee.user_id:
            try:
                AccessService.assign_job_role(user=employee.user, job_role=employee.job_role,
                                              effective_from=timezone.localdate(), assigned_by=by)
            except AccessServiceError as exc:
                raise TrainingServiceError(str(exc)) from exc
        return employee

    @staticmethod
    @transaction.atomic
    def invite(*, employee: Employee, email: str, by) -> tuple[Employee, str, bool]:
        """Create the employee's login (Staff access, their job role) and email the set-password link."""
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager invites employees to the app.')
        if employee.user_id:
            raise TrainingServiceError(f'{employee.name} already has a login ({employee.user.email}).')
        if employee.roster_status != RosterStatus.ACTIVE:
            raise TrainingServiceError('Only active employees can be invited.')
        first, last = split_name(employee.name)
        try:
            user = create_invited_user(organization_id=employee.organization_id, email=email, first_name=first,
                                       last_name=last, job_title=employee.job_role.name if employee.job_role else '')
            AccessService.set_access(user=user, profile=AccessProfile.STAFF, extra_capabilities=[], changed_by=by)
            if employee.job_role:
                AccessService.assign_job_role(user=user, job_role=employee.job_role,
                                              effective_from=timezone.localdate(), assigned_by=by)
        except (InviteError, AccessServiceError) as exc:
            raise TrainingServiceError(str(exc)) from exc
        employee.user, employee.email = user, user.email
        employee.invited_at, employee.invited_by = timezone.now(), by
        employee.save(update_fields=['user', 'email', 'invited_at', 'invited_by', 'updated_at'])
        link, sent = send_link(user, invited_by=by)
        return employee, link, sent

    @staticmethod
    def resend(*, employee: Employee, by) -> tuple[str, bool]:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager invites employees to the app.')
        if not employee.user_id:
            raise TrainingServiceError('Invite the employee first.')
        if not awaiting_first_login(employee.user):
            raise TrainingServiceError('They have already set a password. They can use "Forgot password?" on the sign-in page.')
        Employee.objects.filter(pk=employee.pk).update(invited_at=timezone.now(), invited_by=by)
        return send_link(employee.user, invited_by=by)


def login_state(employee: Employee) -> str:
    if not employee.user_id:
        return 'none'
    if not employee.user.is_active:
        return 'deactivated'
    return 'invited' if awaiting_first_login(employee.user) else 'active'


# ── Records ─────────────────────────────────────────────────────────────────────

class RecordService:

    @staticmethod
    def _record(*, organization_id, employee, requirement, by) -> CompetenceRecord:
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers update competence records.')
        if employee.organization_id != organization_id or requirement.organization_id != organization_id:
            raise TrainingServiceError('Employee or competency not found.')
        record, _ = CompetenceRecord.objects.select_for_update().get_or_create(
            employee=employee, requirement=requirement, defaults={'organization_id': organization_id},
        )
        return record

    @staticmethod
    def _event(record, kind, summary, by, file=None) -> CompetenceEvent:
        if file is not None:
            _check_file(file)
        return CompetenceEvent.objects.create(
            organization_id=record.organization_id, record=record, kind=kind, summary=summary, actor=by,
            file=file or '', file_name=file.name if file else '',
        )

    @staticmethod
    def _refresh_validity(record: CompetenceRecord) -> None:
        """Refresher due = latest evidence or verification date + the competency's refresher months."""
        months = record.requirement.validity_months
        start = max([d for d in (record.completed_on, record.assessed_on) if d], default=None)
        if months and start:
            record.valid_until = add_months(start, months)

    @staticmethod
    @transaction.atomic
    def record_completion(*, organization_id, employee, requirement, completed_on: date, evidence_reference: str, by,
                          valid_until: date | None = None, file=None, session=None) -> CompetenceRecord:
        """Training completed or evidence checked. Never changes the matrix status."""
        record = RecordService._record(organization_id=organization_id, employee=employee, requirement=requirement, by=by)
        _not_future(completed_on, 'completion date')
        if valid_until and valid_until < completed_on:
            raise TrainingServiceError('The expiry date is before the completion date.')
        if not evidence_reference.strip() and file is None and session is None:
            raise TrainingServiceError('Record the evidence: a reference (certificate number, register) or a file.')
        record.completed_on, record.evidence_reference = completed_on, evidence_reference.strip()
        record.completion_session = session
        if valid_until:
            record.valid_until = valid_until
        else:
            record.valid_until = None
            RecordService._refresh_validity(record)
        record.updated_by = by
        record.save()
        summary = f'Completed {completed_on:%d %b %Y}' + (f' ({record.evidence_reference})' if record.evidence_reference else '')
        if record.valid_until:
            summary += f'; refresher due {record.valid_until:%d %b %Y}'
        summary += '.'
        if record.competence_state != CompetenceState.VERIFIED:
            summary += ' Competence still to be verified against the criteria.'
        RecordService._event(record, EventKind.COMPLETION, summary, by, file)
        return record

    @staticmethod
    @transaction.atomic
    def record_assessment(*, organization_id, employee, requirement, data: dict, by, file=None) -> CompetenceRecord:
        record = RecordService._record(organization_id=organization_id, employee=employee, requirement=requirement, by=by)
        state = data['state']
        assessed_on = data.get('assessed_on')
        _not_future(assessed_on, 'assessment date')
        if state == CompetenceState.VERIFIED:
            if not (assessed_on and data.get('assessor_name', '').strip() and data.get('method')):
                raise TrainingServiceError('Record the assessor, the method and the date.')
            if same_person(data['assessor_name'], employee.name):
                raise TrainingServiceError('An employee cannot assess their own competence.')
        elif state == CompetenceState.GAP:
            if not (data.get('gap_action', '').strip() and data.get('action_due')):
                raise TrainingServiceError('Record the development action and its due date for the gap.')
        elif state == CompetenceState.SUPERVISED:
            if not data.get('restrictions', record.restrictions).strip():
                raise TrainingServiceError('Record the supervisor and the limits of supervised work.')
        record.competence_state = state
        for field in ('assessed_on', 'assessor_name', 'assessment_notes', 'gap_action', 'action_owner', 'action_due'):
            if field in data:
                setattr(record, field, data[field])
        record.assessment_method = data.get('method', '')
        if 'restrictions' in data:
            record.restrictions = data['restrictions']
        record.source = ''
        if state == CompetenceState.VERIFIED:
            RecordService._refresh_validity(record)
        record.updated_by = by
        record.save()
        label = CompetenceState(state).label
        summary = f'{label}' + (f' by {record.assessor_name}' if record.assessor_name and assessed_on else '') + \
            (f' on {assessed_on:%d %b %Y}' if assessed_on else '') + '.'
        if state == CompetenceState.GAP:
            summary += f' Action: {record.gap_action} (due {record.action_due:%d %b %Y}).'
        RecordService._event(record, EventKind.ASSESSMENT, summary, by, file)
        return record

    @staticmethod
    @transaction.atomic
    def set_restrictions(*, organization_id, employee, requirement, restrictions: str, by) -> CompetenceRecord:
        record = RecordService._record(organization_id=organization_id, employee=employee, requirement=requirement, by=by)
        if record.competence_state == CompetenceState.SUPERVISED and not restrictions.strip():
            raise TrainingServiceError('Supervised development needs its limits recorded.')
        record.restrictions = restrictions.strip()
        record.updated_by = by
        record.save()
        RecordService._event(record, EventKind.RESTRICTION,
                             f'Restrictions: {record.restrictions}' if record.restrictions else 'Restrictions removed.', by)
        return record

    @staticmethod
    @transaction.atomic
    def set_applicability(*, organization_id, employee, requirement, applies: str | None, reason: str, by) -> None:
        """Assign a (conditional) requirement to one employee, mark it N/A with a reason, or go back to the role matrix."""
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers change applicability.')
        if employee.organization_id != organization_id or requirement.organization_id != organization_id:
            raise TrainingServiceError('Employee or competency not found.')
        if applies is None:
            WorkerApplicability.objects.filter(employee=employee, requirement=requirement).delete()
            summary = 'Back to the role matrix.'
        else:
            if not reason.strip():
                raise TrainingServiceError('Give the reason, e.g. the assigned activity or why it does not apply.')
            WorkerApplicability.objects.update_or_create(
                employee=employee, requirement=requirement,
                defaults={'organization_id': organization_id, 'applies': applies, 'reason': reason.strip(), 'set_by': by},
            )
            summary = ('Required (assigned)' if applies == WorkerApplicability.APPLIES else 'N/A') + f': {reason.strip()}'
        record = RecordService._record(organization_id=organization_id, employee=employee, requirement=requirement, by=by)
        RecordService._event(record, EventKind.APPLICABILITY, summary, by)


# ── Task authorization (GPS-HRF-720-009) ─────────────────────────────────────────

def ensure_tasks(organization_id) -> None:
    """The 720-009 task catalogue, when the organization has none yet."""
    if AuthorizationTask.objects.filter(organization_id=organization_id).exclude(code='M6').exists():
        return
    for code, task, technical, critical in TASKS:
        AuthorizationTask.objects.get_or_create(
            organization_id=organization_id, code=code,
            defaults={'task': task, 'technical_criteria': technical, 'critical_criteria': critical},
        )


def authorization_status(a: TaskAuthorization, today: date | None = None) -> str:
    """The register's Current status formula (GPS-HRF-720-009, column W)."""
    today = today or timezone.localdate()
    if a.is_superseded:
        return AuthorizationStatus.SUPERSEDED
    if not (a.task_id and a.scope and a.assessment_ref):
        return AuthorizationStatus.PENDING
    if a.decision == Decision.RESTRICTED:
        return AuthorizationStatus.RESTRICTED
    in_date = lambda d: d is not None and d >= today  # noqa: E731
    credential_ok = a.credential_expiry is None or a.credential_expiry >= today
    if a.decision == Decision.SUPERVISED:
        ok = (a.restrictions and a.approver and a.authorization_date and a.authorization_ref
              and in_date(a.reassessment_due) and in_date(a.annual_review_due) and credential_ok)
        return AuthorizationStatus.SUPERVISED if ok else AuthorizationStatus.HOLD
    if a.decision != Decision.AUTHORIZED:
        return AuthorizationStatus.PENDING
    if authorization_missing(a):
        return AuthorizationStatus.HOLD
    if a.reassessment_due < today or a.annual_review_due < today or not credential_ok:
        return AuthorizationStatus.REVIEW_OVERDUE
    return AuthorizationStatus.AUTHORIZED


def authorization_missing(a) -> list[str]:
    """What the 720-007 decision rule still needs before independent work can be authorized."""
    missing = []
    if a.rating not in (Rating.INDEPENDENT, Rating.ADVANCED):
        missing.append('a rating of 2 or 3')
    if a.critical_result not in (CriticalResult.PASSED, CriticalResult.NA):
        missing.append('critical criteria passed')
    if a.hse_verification != Verification.PASSED or not a.hse_reviewer or not a.hse_date:
        missing.append('HSE verification passed, with reviewer and date')
    if not (a.approver and a.authorization_date and a.authorization_ref):
        missing.append('the Operations approver, authorization date and reference')
    if not (a.reassessment_due and a.annual_review_due):
        missing.append('the reassessment and annual review due dates')
    if not a.evidence_ref and not a.file:
        missing.append('the evidence reference')
    return missing


AUTH_FIELDS = ['scope', 'assessment_ref', 'assessment_date', 'assessor', 'rating', 'critical_result', 'hse_verification',
               'hse_reviewer', 'hse_date', 'decision', 'approver', 'authorization_date', 'authorization_ref',
               'reassessment_due', 'annual_review_due', 'credential_expiry', 'evidence_ref', 'restrictions']


class AuthorizationService:

    @staticmethod
    def _check(a: TaskAuthorization) -> None:
        if not a.scope.strip():
            raise TrainingServiceError('Record the scope, model and limits.')
        if same_person(a.assessor, a.employee.name):
            raise TrainingServiceError('An employee cannot assess their own competence.')
        for field, label in (('assessment_date', 'assessment date'), ('hse_date', 'HSE verification date'),
                             ('authorization_date', 'authorization date')):
            _not_future(getattr(a, field), label)
        if a.hse_date and a.assessment_date and a.hse_date < a.assessment_date:
            raise TrainingServiceError('HSE verification comes after the assessment.')
        if a.decision == Decision.AUTHORIZED:
            missing = authorization_missing(a)
            if missing:
                raise TrainingServiceError('Independent work can be authorized only with ' + '; '.join(missing) + '.')
            if a.authorization_date < a.hse_date:
                raise TrainingServiceError('Operations authorizes after HSE verification.')
        elif a.decision == Decision.SUPERVISED and not a.restrictions.strip():
            raise TrainingServiceError('Record the supervision and restrictions.')
        elif a.decision == Decision.RESTRICTED and not a.restrictions.strip():
            raise TrainingServiceError('Record the restrictions.')
        if a.decision != Decision.PENDING and not (a.approver and a.authorization_date):
            raise TrainingServiceError('Record the Operations approver and the decision date.')

    @staticmethod
    def _event(a, kind, summary, by):
        AuthorizationEvent.objects.create(organization_id=a.organization_id, authorization=a, kind=kind,
                                          summary=summary, actor=by)

    @staticmethod
    @transaction.atomic
    def record(*, organization_id, employee: Employee, task: AuthorizationTask, data: dict, by, file=None) -> TaskAuthorization:
        """A new register row. A decided row for the same employee, task and scope is superseded, never overwritten."""
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers keep the authorization register.')
        if employee.organization_id != organization_id or task.organization_id != organization_id:
            raise TrainingServiceError('Employee or task not found.')
        a = TaskAuthorization(organization_id=organization_id, employee=employee, task=task, created_by=by,
                              **{k: v for k, v in data.items() if k in AUTH_FIELDS})
        a.scope = a.scope.strip()
        if file is not None:
            _check_file(file)
            a.file, a.file_name = file, file.name
        AuthorizationService._check(a)
        previous = list(TaskAuthorization.objects.select_for_update().filter(
            employee=employee, task=task, scope__iexact=a.scope, is_superseded=False))
        a.save()
        AuthorizationService._event(a, 'recorded', f'{task.code} {a.scope}: {a.get_decision_display()}'
                                    + (f' by {a.approver} on {a.authorization_date:%d %b %Y}' if a.authorization_date else '')
                                    + '.', by)
        for old in previous:
            old.is_superseded, old.superseded_by = True, a
            old.save(update_fields=['is_superseded', 'superseded_by', 'updated_at'])
            AuthorizationService._event(old, 'superseded', 'Superseded by a new decision.', by)
        return a

    @staticmethod
    @transaction.atomic
    def update(*, authorization: TaskAuthorization, data: dict, by, file=None) -> TaskAuthorization:
        """Fill in a pending row (assessment, HSE verification, then the decision). A decided row is fixed."""
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers keep the authorization register.')
        a = TaskAuthorization.objects.select_for_update().select_related('employee', 'task').get(pk=authorization.pk)
        if a.is_superseded or a.decision != Decision.PENDING:
            raise TrainingServiceError('A decided or superseded row is kept as it is; record a new decision instead.')
        changed = []
        for field in AUTH_FIELDS:
            if field in data and data[field] != getattr(a, field):
                setattr(a, field, data[field])
                changed.append(TaskAuthorization._meta.get_field(field).verbose_name)
        if file is not None:
            _check_file(file)
            a.file, a.file_name = file, file.name
            changed.append('evidence file')
        AuthorizationService._check(a)
        a.save()
        if changed:
            summary = 'Updated: ' + ', '.join(changed) + '.'
            if a.decision != Decision.PENDING:
                summary = f'Decision: {a.get_decision_display()} by {a.approver}. ' + summary
            AuthorizationService._event(a, 'updated', summary, by)
        return a


# ── Sessions (training plan and delivery) ───────────────────────────────────────

class SessionService:

    @staticmethod
    def _check(by):
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers plan sessions.')

    @staticmethod
    def _set_invitees(session: TrainingSession, employees) -> None:
        if any(e.organization_id != session.organization_id for e in employees):
            raise TrainingServiceError('Employee not found.')
        session.attendees.exclude(employee__in=employees).delete()
        for e in employees:
            SessionAttendee.objects.get_or_create(session=session, employee=e)

    @staticmethod
    @transaction.atomic
    def create(*, organization_id, data: dict, by) -> TrainingSession:
        SessionService._check(by)
        data = dict(data)
        requirements = data.pop('requirements', [])
        invitees = data.pop('invitees', [])
        if not requirements:
            raise TrainingServiceError('Link the session to at least one competency from the needs analysis.')
        if any(r.organization_id != organization_id for r in requirements):
            raise TrainingServiceError('Competency not found.')
        if not data.get('planned_date'):
            data['status'] = SessionStatus.NOT_SCHEDULED
        if not data.get('programme_year'):
            data['programme_year'] = (data.get('planned_date') or timezone.localdate()).year
        if not data.get('plan_ref') and len(requirements) == 1:
            data['plan_ref'] = requirements[0].code
        session = TrainingSession.objects.create(
            organization_id=organization_id, created_by=by,
            reference_number=next_reference(TrainingSession, organization_id, 'TRN'), **data,
        )
        session.requirements.set(requirements)
        SessionService._set_invitees(session, invitees)
        return session

    @staticmethod
    @transaction.atomic
    def update(*, session: TrainingSession, data: dict, by) -> TrainingSession:
        SessionService._check(by)
        session = TrainingSession.objects.select_for_update().get(pk=session.pk)
        if session.status not in OPEN_SESSION_STATUSES:
            raise TrainingServiceError('A completed or cancelled session is kept as it is.')
        data = dict(data)
        requirements = data.pop('requirements', None)
        invitees = data.pop('invitees', None)
        if 'status' in data and data['status'] not in OPEN_SESSION_STATUSES:
            raise TrainingServiceError('Use "Mark completed" or "Cancel" for those.')
        for field, value in data.items():
            setattr(session, field, value)
        if session.status == SessionStatus.NOT_SCHEDULED and session.planned_date:
            session.status = SessionStatus.PLANNED
        if session.status in (SessionStatus.PLANNED, SessionStatus.IN_PROGRESS) and not session.planned_date:
            raise TrainingServiceError('A planned session needs a date.')
        session.save()
        if requirements is not None:
            if not requirements:
                raise TrainingServiceError('Link the session to at least one competency.')
            session.requirements.set(requirements)
        if invitees is not None:
            SessionService._set_invitees(session, invitees)
        return session

    @staticmethod
    @transaction.atomic
    def mark_held(*, session: TrainingSession, actual_date: date, attendance: dict, follow_up_date: date | None,
                  by) -> TrainingSession:
        """
        Record that the session took place and who attended. Attendees get the training
        recorded; the matrix status stays as it was until competence is verified.
        """
        SessionService._check(by)
        session = TrainingSession.objects.select_for_update().get(pk=session.pk)
        if session.status not in OPEN_SESSION_STATUSES:
            raise TrainingServiceError('Only an open session can be marked completed.')
        _not_future(actual_date, 'session date')
        attendees = list(session.attendees.select_related('employee'))
        if not attendees:
            raise TrainingServiceError('Add the participants first.')
        missing = [a.employee.name for a in attendees if str(a.employee_id) not in attendance]
        if missing:
            raise TrainingServiceError('Record attendance for everyone invited: ' + ', '.join(missing) + '.')
        if not follow_up_date or follow_up_date < actual_date:
            raise TrainingServiceError('Agree the follow-up date for evaluating how the training is applied at work.')
        for a in attendees:
            value = attendance[str(a.employee_id)]
            if value not in (Attendance.ATTENDED, Attendance.ABSENT):
                raise TrainingServiceError('Attendance is attended or absent.')
            a.attendance = value
            a.save(update_fields=['attendance'])
        session.status, session.actual_date, session.follow_up_date = SessionStatus.HELD, actual_date, follow_up_date
        session.date_is_month = False
        session.expected_attendance = len(attendees)
        session.actual_attendance = sum(1 for a in attendees if a.attendance == Attendance.ATTENDED)
        session.save()
        for a in attendees:
            if a.attendance != Attendance.ATTENDED:
                continue
            for requirement in session.requirements.all():
                RecordService.record_completion(
                    organization_id=session.organization_id, employee=a.employee, requirement=requirement,
                    completed_on=actual_date, evidence_reference=f'{session.reference_number} attendance', by=by,
                    session=session,
                )
        return session

    @staticmethod
    @transaction.atomic
    def cancel(*, session: TrainingSession, reason: str, by) -> TrainingSession:
        SessionService._check(by)
        session = TrainingSession.objects.select_for_update().get(pk=session.pk)
        if session.status not in OPEN_SESSION_STATUSES:
            raise TrainingServiceError('Only an open session can be cancelled.')
        if not reason.strip():
            raise TrainingServiceError('Say why the session is cancelled.')
        session.status, session.cancel_reason = SessionStatus.CANCELLED, reason.strip()
        session.save()
        return session

    @staticmethod
    @transaction.atomic
    def record_effectiveness(*, session: TrainingSession, result: str, note: str, evaluated_on: date, by) -> TrainingSession:
        """Whether the training is applied at work — separate from attendance and from competence."""
        SessionService._check(by)
        session = TrainingSession.objects.select_for_update().get(pk=session.pk)
        if session.status != SessionStatus.HELD:
            raise TrainingServiceError('Effectiveness is evaluated after the session is held.')
        if result not in (Effectiveness.EFFECTIVE, Effectiveness.NOT_EFFECTIVE):
            raise TrainingServiceError('Record effective or not effective.')
        _not_future(evaluated_on, 'evaluation date')
        if session.actual_date and evaluated_on < session.actual_date:
            raise TrainingServiceError('The evaluation is after the session.')
        if not note.strip():
            raise TrainingServiceError('Record what was observed at work.')
        session.effectiveness, session.effectiveness_note, session.evaluated_on = result, note.strip(), evaluated_on
        session.save()
        return session

    @staticmethod
    def gap_candidates(organization_id, requirement: CompetenceRequirement) -> list:
        """Employees for whom the competency is required and not met: participants for 'Plan session for gaps'."""
        today = timezone.localdate()
        employees, _, cells = _grid(organization_id, today)
        return [e for e in employees
                if cells[(e.id, requirement.id)].status in (*UNMET, CellStatus.NOT_ASSESSED)]


def plan_years(organization_id) -> list[int]:
    years = set(TrainingSession.objects.filter(organization_id=organization_id).exclude(programme_year=None)
                .values_list('programme_year', flat=True))
    return sorted(years | {timezone.localdate().year})


# ── Monitoring ──────────────────────────────────────────────────────────────────

def attention(organization_id, today: date | None = None) -> dict:
    """Monthly review figures (HSP-720 §10): gaps, expiry, assessments, authorizations, plan follow-up."""
    today = today or timezone.localdate()
    counts = summary(organization_id, today)
    sessions = TrainingSession.objects.filter(organization_id=organization_id)
    authorizations = TaskAuthorization.objects.filter(organization_id=organization_id, is_superseded=False,
                                                      employee__roster_status=RosterStatus.ACTIVE)
    statuses = [authorization_status(a, today) for a in authorizations]
    return {
        **counts,
        'assessments_pending': counts['not_assessed'],
        'sessions_overdue': sessions.filter(status__in=(SessionStatus.PLANNED, SessionStatus.IN_PROGRESS),
                                            planned_date__lt=today).count(),
        'evaluations_due': sessions.filter(status=SessionStatus.HELD, effectiveness=Effectiveness.PENDING,
                                           follow_up_date__lte=today).count(),
        'authorizations_hold': sum(1 for s in statuses if s in (AuthorizationStatus.HOLD,
                                                                AuthorizationStatus.REVIEW_OVERDUE)),
    }

