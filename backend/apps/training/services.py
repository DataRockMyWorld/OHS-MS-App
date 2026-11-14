"""
Competence, training and awareness, following GPS-HSP-720.

Rules:
- Requirements come from roles (job role → requirements), plus requirements
  added for one worker; a requirement can be marked not applicable to a
  worker only with a reason.
- Training (or checked evidence), competence assessment and authorization
  are separate. Attendance never verifies competence; an assessment does,
  for requirements that need one. Practical task competence needs a
  practical demonstration, workplace observation or recognised evidence.
- A gap needs a development action and due date; supervised development
  needs its limits recorded. Losing verified competence withdraws
  authorization.
- Authorization of independent work needs verified competence first.
- Sessions are planned, then held (attendance recorded per invitee) and
  later evaluated for effectiveness; each is a separate step.
- Every change writes a CompetenceEvent.
"""
import calendar
import os
from dataclasses import dataclass
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.accounts.services import AccessService
from apps.core.numbering import next_reference
from .constants import (
    AssessmentMethod, Attendance, CellStatus, CompetenceState, Effectiveness, EventKind, EVIDENCE_MIME_TYPES,
    EXPIRING_SOON_DAYS, MAX_EVIDENCE_BYTES, RequirementKind, SessionStatus, STARTER_REQUIREMENTS,
)
from .models import (
    CompetenceEvent, CompetenceRecord, CompetenceRequirement, RoleRequirement, SessionAttendee, TrainingSession,
    WorkerApplicability,
)

User = get_user_model()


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


def _same_person(a: str, b: str) -> bool:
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


def members(organization_id):
    return User.objects.filter(organization_id=organization_id, is_active=True).exclude(role='super_admin')


# ── Requirements and applicability ───────────────────────────────────────────────

class RequirementService:

    @staticmethod
    @transaction.atomic
    def save(*, organization_id, data: dict, by, requirement: CompetenceRequirement | None = None) -> CompetenceRequirement:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager defines competence requirements.')
        data = dict(data)
        job_roles = data.pop('job_roles', None)
        name = data.get('name', requirement.name if requirement else '').strip()
        if not name:
            raise TrainingServiceError('Name the requirement.')
        clash = CompetenceRequirement.objects.filter(organization_id=organization_id, name__iexact=name)
        if requirement:
            clash = clash.exclude(pk=requirement.pk)
        if clash.exists():
            raise TrainingServiceError('A requirement with that name exists.')
        if data.get('kind', getattr(requirement, 'kind', None)) == RequirementKind.PRACTICAL and \
                not data.get('requires_assessment', getattr(requirement, 'requires_assessment', True)):
            raise TrainingServiceError('Practical task competence must be assessed; attendance alone does not establish it.')
        if requirement is None:
            requirement = CompetenceRequirement.objects.create(organization_id=organization_id, created_by=by, **data)
        else:
            for field, value in data.items():
                setattr(requirement, field, value)
            requirement.save()
        if job_roles is not None:
            if any(r.organization_id != organization_id for r in job_roles):
                raise TrainingServiceError('Job role not found.')
            RoleRequirement.objects.filter(requirement=requirement).exclude(job_role__in=job_roles).delete()
            for role in job_roles:
                RoleRequirement.objects.get_or_create(organization_id=organization_id, job_role=role, requirement=requirement)
        return requirement

    @staticmethod
    @transaction.atomic
    def add_starter_set(*, organization_id, by) -> int:
        """HSP-720 §4 starting points, unassigned and without intervals, for HSE and Operations to confirm."""
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager defines competence requirements.')
        existing = set(CompetenceRequirement.objects.filter(organization_id=organization_id).values_list('name', flat=True))
        created = 0
        for name, kind, assess, authorize, critical, criteria in STARTER_REQUIREMENTS:
            if name in existing:
                continue
            CompetenceRequirement.objects.create(
                organization_id=organization_id, name=name, kind=kind, requires_assessment=assess,
                requires_authorization=authorize, critical=critical, criteria=criteria, source='GPS-HSP-720 §4',
                created_by=by,
            )
            created += 1
        return created


def applicability(user, on: date | None = None) -> dict:
    """requirement_id → ('required' | 'not_applicable', reason) for every requirement that concerns the worker."""
    on = on or timezone.localdate()
    role = AccessService.job_role_on(user, on)
    result = {}
    if role:
        for rid in RoleRequirement.objects.filter(job_role=role, requirement__is_active=True).values_list('requirement_id', flat=True):
            result[rid] = ('required', '')
    for a in WorkerApplicability.objects.filter(user=user, requirement__is_active=True):
        if a.applies == WorkerApplicability.APPLIES:
            result[a.requirement_id] = ('required', a.reason)
        elif a.requirement_id in result:
            result[a.requirement_id] = ('not_applicable', a.reason)
    return result


@dataclass
class Cell:
    status: str
    competence: str | None
    authorization: str | None
    compliant: bool | None
    expiring: bool
    valid_until: date | None
    completed_on: date | None
    restrictions: str
    reason: str

    def as_dict(self) -> dict:
        return {**self.__dict__, 'valid_until': self.valid_until, 'completed_on': self.completed_on}


def evaluate(requirement: CompetenceRequirement, record: CompetenceRecord | None, applies: tuple | None,
             today: date | None = None) -> Cell:
    """One matrix cell: training/evidence status, competence and authorization, kept apart."""
    today = today or timezone.localdate()
    if applies is None or applies[0] == 'not_applicable':
        status = CellStatus.NOT_REQUIRED if applies is None else CellStatus.NOT_APPLICABLE
        return Cell(status, None, None, None, False, None, None, '', applies[1] if applies else '')
    verified = bool(record) and record.competence_state == CompetenceState.VERIFIED
    if record and record.valid_until and record.valid_until < today:
        status = CellStatus.EXPIRED
    elif record and (record.completed_on or verified):
        status = CellStatus.CURRENT
    else:
        status = CellStatus.NOT_DONE
    competence = (record.competence_state if record else CompetenceState.NOT_ASSESSED) if requirement.requires_assessment else None
    authorization = ('authorized' if record and record.authorized_on else 'not_authorized') if requirement.requires_authorization else None
    compliant = (status == CellStatus.CURRENT and competence in (None, CompetenceState.VERIFIED)
                 and authorization in (None, 'authorized'))
    expiring = bool(status == CellStatus.CURRENT and record and record.valid_until
                    and record.valid_until <= today + timedelta(days=EXPIRING_SOON_DAYS))
    return Cell(status, competence, authorization, compliant, expiring, record.valid_until if record else None,
                record.completed_on if record else None, record.restrictions if record else '', applies[1])


def worker_profile(user, today: date | None = None) -> list[dict]:
    """Every requirement that concerns a worker, with its cell (the worker's own view)."""
    today = today or timezone.localdate()
    applies = applicability(user, today)
    requirements = CompetenceRequirement.objects.filter(pk__in=applies.keys()).order_by('name')
    records = {r.requirement_id: r for r in CompetenceRecord.objects.filter(user=user)}
    return [
        {'requirement': req, 'record': records.get(req.id), 'cell': evaluate(req, records.get(req.id), applies[req.id], today)}
        for req in requirements
    ]


def matrix(organization_id, job_role, today: date | None = None) -> dict:
    """Workers holding a job role (rows) × the role's requirements plus any added for them (columns)."""
    today = today or timezone.localdate()
    workers = [m for m in members(organization_id).order_by('first_name', 'last_name')
               if (r := AccessService.job_role_on(m, today)) and r.id == job_role.id]
    per_worker = {w.id: applicability(w, today) for w in workers}
    columns = set(RoleRequirement.objects.filter(job_role=job_role, requirement__is_active=True)
                  .values_list('requirement_id', flat=True))
    for applies in per_worker.values():
        columns |= {rid for rid, (state, _) in applies.items() if state == 'required'}
    requirements = list(CompetenceRequirement.objects.filter(pk__in=columns).order_by('-critical', 'name'))
    records = {(r.user_id, r.requirement_id): r for r in
               CompetenceRecord.objects.filter(user__in=workers, requirement__in=requirements)}
    cells = {
        str(w.id): {str(req.id): evaluate(req, records.get((w.id, req.id)), per_worker[w.id].get(req.id), today).as_dict()
                    for req in requirements}
        for w in workers
    }
    return {'requirements': requirements, 'workers': workers, 'cells': cells}


def gaps(organization_id, today: date | None = None) -> list[tuple]:
    """(worker, requirement, cell) for every required, non-compliant cell in the organization."""
    today = today or timezone.localdate()
    result = []
    requirements = {r.id: r for r in CompetenceRequirement.objects.filter(organization_id=organization_id, is_active=True)}
    records = {(r.user_id, r.requirement_id): r for r in CompetenceRecord.objects.filter(organization_id=organization_id)}
    for worker in members(organization_id):
        for rid, applies in applicability(worker, today).items():
            req = requirements.get(rid)
            if req is None:
                continue
            cell = evaluate(req, records.get((worker.id, rid)), applies, today)
            if cell.compliant is False:
                result.append((worker, req, cell))
    return result


# ── Records ─────────────────────────────────────────────────────────────────────

class RecordService:

    @staticmethod
    def _record(*, organization_id, user, requirement, by) -> CompetenceRecord:
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers update competence records.')
        if user.organization_id != organization_id or requirement.organization_id != organization_id:
            raise TrainingServiceError('Worker or requirement not found.')
        record, _ = CompetenceRecord.objects.select_for_update().get_or_create(
            user=user, requirement=requirement, defaults={'organization_id': organization_id},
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
    def _extend_validity(record: CompetenceRecord, start: date) -> None:
        months = record.requirement.validity_months
        if months:
            candidate = add_months(start, months)
            if not record.valid_until or candidate > record.valid_until:
                record.valid_until = candidate

    @staticmethod
    @transaction.atomic
    def record_completion(*, organization_id, user, requirement, completed_on: date, evidence_reference: str, by,
                          valid_until: date | None = None, file=None, session=None) -> CompetenceRecord:
        """Training completed or evidence checked. Never changes competence."""
        record = RecordService._record(organization_id=organization_id, user=user, requirement=requirement, by=by)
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
            RecordService._extend_validity(record, completed_on)
            if record.competence_state == CompetenceState.VERIFIED and record.assessed_on:
                RecordService._extend_validity(record, record.assessed_on)
        record.updated_by = by
        record.save()
        summary = f'Completed {completed_on:%d %b %Y}' + (f' ({record.evidence_reference})' if record.evidence_reference else '')
        if record.valid_until:
            summary += f'; valid until {record.valid_until:%d %b %Y}'
        summary += '.'
        if requirement.requires_assessment and record.competence_state != CompetenceState.VERIFIED:
            summary += ' Competence assessment still needed.'
        RecordService._event(record, EventKind.COMPLETION, summary, by, file)
        return record

    @staticmethod
    @transaction.atomic
    def record_assessment(*, organization_id, user, requirement, data: dict, by, file=None) -> CompetenceRecord:
        record = RecordService._record(organization_id=organization_id, user=user, requirement=requirement, by=by)
        if not requirement.requires_assessment:
            raise TrainingServiceError('This requirement has no competence assessment; record completion or evidence.')
        state = data['state']
        assessed_on = data.get('assessed_on')
        _not_future(assessed_on, 'assessment date')
        if state == CompetenceState.VERIFIED:
            if not (assessed_on and data.get('assessor_name', '').strip() and data.get('method')):
                raise TrainingServiceError('Record the assessor, the method and the date.')
            if _same_person(data['assessor_name'], user.full_name):
                raise TrainingServiceError('A worker cannot assess their own competence.')
            if requirement.kind == RequirementKind.PRACTICAL and data['method'] == AssessmentMethod.WRITTEN:
                raise TrainingServiceError('Practical skills need a practical demonstration or workplace observation.')
        elif state == CompetenceState.GAP:
            if not (data.get('gap_action', '').strip() and data.get('action_due')):
                raise TrainingServiceError('Record the development action and its due date for the gap.')
        elif state == CompetenceState.SUPERVISED:
            if not data.get('restrictions', record.restrictions).strip():
                raise TrainingServiceError('Record the supervisor and the limits of supervised work.')
        previous = record.competence_state
        record.competence_state = state
        for field in ('assessed_on', 'assessor_name', 'assessment_notes', 'gap_action', 'action_owner', 'action_due'):
            if field in data:
                setattr(record, field, data[field])
        record.assessment_method = data.get('method', '')
        if 'restrictions' in data:
            record.restrictions = data['restrictions']
        if state == CompetenceState.VERIFIED:
            RecordService._extend_validity(record, assessed_on)
        record.updated_by = by
        record.save()
        label = CompetenceState(state).label
        summary = f'{label}' + (f' by {record.assessor_name}' if record.assessor_name and assessed_on else '') + \
            (f' on {assessed_on:%d %b %Y}' if assessed_on else '') + '.'
        if state == CompetenceState.GAP:
            summary += f' Action: {record.gap_action} (due {record.action_due:%d %b %Y}).'
        RecordService._event(record, EventKind.ASSESSMENT, summary, by, file)
        if previous == CompetenceState.VERIFIED and state != CompetenceState.VERIFIED and record.authorized_on:
            RecordService._revoke(record, 'Competence no longer verified.', by)
        return record

    @staticmethod
    def _revoke(record, reason, by):
        record.authorized_on, record.authorized_by_name, record.authorization_scope = None, '', ''
        record.save()
        RecordService._event(record, EventKind.REVOKED, f'Authorization withdrawn: {reason}', by)

    @staticmethod
    @transaction.atomic
    def authorize(*, organization_id, user, requirement, authorized_by_name: str, authorized_on: date, scope: str,
                  by, file=None) -> CompetenceRecord:
        """Operations' permission for independent work, recorded with its scope (HSP-720 §5, §8)."""
        record = RecordService._record(organization_id=organization_id, user=user, requirement=requirement, by=by)
        if not requirement.requires_authorization:
            raise TrainingServiceError('This requirement does not need authorization.')
        if requirement.requires_assessment and record.competence_state != CompetenceState.VERIFIED:
            raise TrainingServiceError('Independent work is authorized only after competence is verified.')
        if not (authorized_by_name.strip() and authorized_on and scope.strip()):
            raise TrainingServiceError('Record who authorized it, when, and the tasks and limits it covers.')
        _not_future(authorized_on, 'authorization date')
        record.authorized_on, record.authorized_by_name, record.authorization_scope = authorized_on, authorized_by_name.strip(), scope.strip()
        record.updated_by = by
        record.save()
        RecordService._event(record, EventKind.AUTHORIZED,
                             f'Authorized by {record.authorized_by_name} on {authorized_on:%d %b %Y}: {record.authorization_scope}.',
                             by, file)
        return record

    @staticmethod
    @transaction.atomic
    def revoke(*, organization_id, user, requirement, reason: str, by) -> CompetenceRecord:
        record = RecordService._record(organization_id=organization_id, user=user, requirement=requirement, by=by)
        if not record.authorized_on:
            raise TrainingServiceError('There is no authorization to withdraw.')
        if not reason.strip():
            raise TrainingServiceError('Say why the authorization is withdrawn.')
        RecordService._revoke(record, reason.strip(), by)
        return record

    @staticmethod
    @transaction.atomic
    def set_restrictions(*, organization_id, user, requirement, restrictions: str, by) -> CompetenceRecord:
        record = RecordService._record(organization_id=organization_id, user=user, requirement=requirement, by=by)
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
    def set_applicability(*, organization_id, user, requirement, applies: str | None, reason: str, by) -> None:
        """Add a requirement for one worker, mark it not applicable (with a reason), or go back to the role default."""
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers change applicability.')
        if user.organization_id != organization_id or requirement.organization_id != organization_id:
            raise TrainingServiceError('Worker or requirement not found.')
        if applies is None:
            WorkerApplicability.objects.filter(user=user, requirement=requirement).delete()
            summary = 'Back to the role requirements.'
        else:
            if not reason.strip():
                raise TrainingServiceError('Give the reason, e.g. the customer requirement or why it does not apply.')
            WorkerApplicability.objects.update_or_create(
                user=user, requirement=requirement,
                defaults={'organization_id': organization_id, 'applies': applies, 'reason': reason.strip(), 'set_by': by},
            )
            summary = ('Also required' if applies == WorkerApplicability.APPLIES else 'Not applicable') + f': {reason.strip()}'
        record = RecordService._record(organization_id=organization_id, user=user, requirement=requirement, by=by)
        RecordService._event(record, EventKind.APPLICABILITY, summary, by)


# ── Sessions (Training Plan and Tracker) ────────────────────────────────────────

class SessionService:

    @staticmethod
    def _check(by):
        _require(by, Capability.TRAINING_MAINTAIN, 'Only training record keepers plan sessions.')

    @staticmethod
    def _set_invitees(session: TrainingSession, users) -> None:
        if any(u.organization_id != session.organization_id for u in users):
            raise TrainingServiceError('Worker not found.')
        session.attendees.exclude(user__in=users).delete()
        for u in users:
            SessionAttendee.objects.get_or_create(session=session, user=u)

    @staticmethod
    @transaction.atomic
    def create(*, organization_id, data: dict, by) -> TrainingSession:
        SessionService._check(by)
        data = dict(data)
        requirements = data.pop('requirements', [])
        invitees = data.pop('invitees', [])
        if not requirements:
            raise TrainingServiceError('Link the session to at least one requirement from the needs assessment.')
        if any(r.organization_id != organization_id for r in requirements):
            raise TrainingServiceError('Requirement not found.')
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
        if session.status != SessionStatus.PLANNED:
            raise TrainingServiceError('Only a planned session can be changed.')
        data = dict(data)
        requirements = data.pop('requirements', None)
        invitees = data.pop('invitees', None)
        for field, value in data.items():
            setattr(session, field, value)
        session.save()
        if requirements is not None:
            if not requirements:
                raise TrainingServiceError('Link the session to at least one requirement.')
            session.requirements.set(requirements)
        if invitees is not None:
            SessionService._set_invitees(session, invitees)
        return session

    @staticmethod
    @transaction.atomic
    def mark_held(*, session: TrainingSession, actual_date: date, attendance: dict, follow_up_date: date | None,
                  by) -> TrainingSession:
        """
        Record that the session took place and who attended. Attendees get the
        training recorded; competence stays as it was until assessed.
        """
        SessionService._check(by)
        session = TrainingSession.objects.select_for_update().get(pk=session.pk)
        if session.status != SessionStatus.PLANNED:
            raise TrainingServiceError('Only a planned session can be marked as held.')
        _not_future(actual_date, 'session date')
        attendees = list(session.attendees.select_related('user'))
        if not attendees:
            raise TrainingServiceError('Invite the workers first.')
        missing = [a.user.full_name for a in attendees if str(a.user_id) not in attendance]
        if missing:
            raise TrainingServiceError('Record attendance for everyone invited: ' + ', '.join(missing) + '.')
        if not follow_up_date or follow_up_date < actual_date:
            raise TrainingServiceError('Agree the follow-up date for evaluating how the training is applied at work.')
        for a in attendees:
            value = attendance[str(a.user_id)]
            if value not in (Attendance.ATTENDED, Attendance.ABSENT):
                raise TrainingServiceError('Attendance is attended or absent.')
            a.attendance = value
            a.save(update_fields=['attendance'])
        session.status, session.actual_date, session.follow_up_date = SessionStatus.HELD, actual_date, follow_up_date
        session.save()
        for a in attendees:
            if a.attendance != Attendance.ATTENDED:
                continue
            for requirement in session.requirements.all():
                RecordService.record_completion(
                    organization_id=session.organization_id, user=a.user, requirement=requirement,
                    completed_on=actual_date, evidence_reference=f'{session.reference_number} attendance', by=by,
                    session=session,
                )
        return session

    @staticmethod
    @transaction.atomic
    def cancel(*, session: TrainingSession, reason: str, by) -> TrainingSession:
        SessionService._check(by)
        session = TrainingSession.objects.select_for_update().get(pk=session.pk)
        if session.status != SessionStatus.PLANNED:
            raise TrainingServiceError('Only a planned session can be cancelled.')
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
        if evaluated_on < session.actual_date:
            raise TrainingServiceError('The evaluation is after the session.')
        if not note.strip():
            raise TrainingServiceError('Record what was observed at work.')
        session.effectiveness, session.effectiveness_note, session.evaluated_on = result, note.strip(), evaluated_on
        session.save()
        return session

    @staticmethod
    def gap_candidates(organization_id, requirement: CompetenceRequirement) -> list:
        """Workers for whom the requirement is required and not met: invitees for 'Plan session for gaps'."""
        return [w for w, req, _ in gaps(organization_id) if req.id == requirement.id]


# ── Monitoring ──────────────────────────────────────────────────────────────────

def attention(organization_id, today: date | None = None) -> dict:
    """Monthly review figures (HSP-720 §10): gaps, expiry, pending assessments, plan follow-up."""
    today = today or timezone.localdate()
    found = gaps(organization_id, today)
    expiring = CompetenceRecord.objects.filter(
        organization_id=organization_id, valid_until__gte=today,
        valid_until__lte=today + timedelta(days=EXPIRING_SOON_DAYS),
    ).count()
    sessions = TrainingSession.objects.filter(organization_id=organization_id)
    return {
        'gaps': len(found),
        'critical_gaps': sum(1 for _, req, _ in found if req.critical),
        'expired': sum(1 for _, _, cell in found if cell.status == CellStatus.EXPIRED),
        'expiring': expiring,
        'assessments_pending': sum(
            1 for _, req, cell in found
            if req.requires_assessment and cell.completed_on and cell.competence == CompetenceState.NOT_ASSESSED
        ),
        'sessions_overdue': sessions.filter(status=SessionStatus.PLANNED, planned_date__lt=today).count(),
        'evaluations_due': sessions.filter(status=SessionStatus.HELD, effectiveness=Effectiveness.PENDING,
                                           follow_up_date__lte=today).count(),
    }
