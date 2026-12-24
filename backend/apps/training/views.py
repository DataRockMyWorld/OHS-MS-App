import mimetypes

from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.accounts.models import JobRole
from apps.core.permissions import CapabilityPermission, requires
from apps.core.serializers import TenantScopedSerializerMixin
from .constants import AssessmentMethod, CompetenceState, Decision, RosterStatus, SessionStatus
from .models import (
    CompetenceEvent, CompetenceRecord, CompetenceRequirement, Employee, RoleRequirement,
    TaskAuthorization, TrainingSession, WorkerApplicability,
)
from .services import (
    AuthorizationService, EmployeeService, RecordService, RequirementService, SessionService, TrainingPermissionError,
    TrainingServiceError, applicability, attention, authorization_status, employee_for_user, evaluate, login_state,
    matrix, plan_years, worker_profile,
)
from . import workbook


def service_call(fn):
    try:
        return fn(), None
    except TrainingPermissionError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except TrainingServiceError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def sees_matrix(user) -> bool:
    return user.has_capability(Capability.TEAM_VIEW) or user.has_capability(Capability.TRAINING_MAINTAIN)


class MatrixPermission(CapabilityPermission):
    """Read: the team directory or training record keepers. Write: per view."""
    def has_permission(self, request, view):
        return super().has_permission(request, view) and sees_matrix(request.user)


class RequirementPermission(MatrixPermission):
    write = Capability.OHS_MANAGE


class KeeperPermission(MatrixPermission):
    write = Capability.TRAINING_MAINTAIN


# ── Shapes ──────────────────────────────────────────────────────────────────────

def requirement_stub(req: CompetenceRequirement) -> dict:
    return {'id': str(req.id), 'code': req.code, 'name': req.name, 'category': req.category,
            'category_display': req.get_category_display(), 'critical': req.critical,
            'validity_months': req.validity_months, 'in_programme': req.in_programme}


def employee_stub(e: Employee) -> dict:
    return {'id': str(e.id), 'employee_id': e.employee_id, 'name': e.name,
            'job_role': str(e.job_role_id) if e.job_role_id else None,
            'job_role_name': e.job_role.name if e.job_role else ''}


def employee_data(e: Employee, gaps: int | None = None) -> dict:
    return {**employee_stub(e), 'previous_role': e.previous_role, 'roster_status': e.roster_status,
            'roster_status_display': e.get_roster_status_display(), 'duties_location': e.duties_location,
            'email': e.user.email if e.user_id else e.email, 'login': login_state(e),
            'invited_at': e.invited_at, 'invited_by': e.invited_by.full_name if e.invited_by_id else None,
            'gaps': gaps}


def compact(cell) -> dict:
    return {'s': cell.status, 'l': cell.level, 'e': cell.expiring, 'n': cell.evidence_needed}


def record_detail(record: CompetenceRecord | None) -> dict | None:
    if record is None:
        return None
    method = record.assessment_method
    return {
        'completed_on': record.completed_on, 'provider': record.provider, 'evidence_reference': record.evidence_reference,
        'completion_session': record.completion_session.reference_number if record.completion_session else None,
        'valid_until': record.valid_until, 'competence_state': record.competence_state,
        'competence_state_display': record.get_competence_state_display(), 'assessed_on': record.assessed_on,
        'assessor_name': record.assessor_name, 'assessment_method': method,
        'assessment_method_display': AssessmentMethod(method).label if method in AssessmentMethod.values else method,
        'assessment_notes': record.assessment_notes, 'gap_action': record.gap_action,
        'action_owner': record.action_owner, 'action_due': record.action_due, 'restrictions': record.restrictions,
        'source': record.source, 'workbook_ref': record.workbook_ref,
        'updated_by': record.updated_by.full_name if record.updated_by else None, 'updated_at': record.updated_at,
        'events': [
            {'id': str(e.id), 'kind': e.kind, 'kind_display': e.get_kind_display(), 'summary': e.summary,
             'file_name': e.file_name, 'has_file': bool(e.file), 'actor': e.actor.full_name, 'created_at': e.created_at}
            for e in record.events.select_related('actor')
        ],
    }


def authorization_data(a: TaskAuthorization, detail: bool = False) -> dict:
    data = {
        'id': str(a.id), 'employee': employee_stub(a.employee),
        'requirement': {'id': str(a.requirement_id), 'name': a.requirement.name},
        'scope': a.scope, 'decision': a.decision, 'approver': a.approver, 'authorized_on': a.authorized_on,
        'review_due': a.review_due, 'restrictions': a.restrictions, 'has_file': bool(a.file),
        'file_name': a.file_name, 'is_superseded': a.is_superseded, 'status': authorization_status(a),
    }
    if detail:
        data['events'] = [{'id': str(e.id), 'kind': e.kind, 'summary': e.summary, 'actor': e.actor.full_name,
                           'created_at': e.created_at} for e in a.events.select_related('actor')]
    return data


def session_data(s: TrainingSession, detail: bool = False) -> dict:
    attendees = list(s.attendees.select_related('employee', 'employee__job_role'))
    named = bool(attendees)
    data = {
        'id': str(s.id), 'reference_number': s.reference_number, 'title': s.title, 'plan_ref': s.plan_ref,
        'programme_year': s.programme_year, 'planned_date': s.planned_date, 'date_is_month': s.date_is_month,
        'actual_date': s.actual_date, 'status': s.status, 'status_display': s.get_status_display(),
        'target_group': s.target_group, 'baseline_gaps': s.baseline_gaps,
        'budget': str(s.budget) if s.budget is not None else None, 'evidence': s.evidence,
        'requirements': [requirement_stub(r) for r in s.requirements.all()],
        'invited': len(attendees) if named else s.expected_attendance,
        'attended': sum(1 for a in attendees if a.attendance == 'attended') if named and s.status == SessionStatus.HELD
        else s.actual_attendance,
        'attendance_by_count': not named and (s.expected_attendance is not None or s.actual_attendance is not None),
        'effectiveness': s.effectiveness, 'effectiveness_display': s.get_effectiveness_display(),
        'follow_up_date': s.follow_up_date, 'trainer_name': s.trainer_name,
    }
    if detail:
        data.update({
            'intended_outcome': s.intended_outcome, 'location': s.location, 'method': s.method,
            'trainer_competence': s.trainer_competence, 'effectiveness_note': s.effectiveness_note,
            'evaluated_on': s.evaluated_on, 'cancel_reason': s.cancel_reason, 'created_by': s.created_by.full_name,
            'attendees': [{'employee': employee_stub(a.employee), 'attendance': a.attendance, 'note': a.note}
                          for a in attendees],
        })
    return data


# ── Overview and matrix ──────────────────────────────────────────────────────────

class OverviewView(APIView):
    """GET /training/overview/: tab counts, the status line and the workbook's document control."""
    permission_classes = [MatrixPermission]

    def get(self, request):
        from apps.context.control import control_data
        from apps.context.constants import Register
        from apps.context.models import RegisterControl
        org = request.user.organization_id
        year = timezone.localdate().year
        control = RegisterControl.objects.filter(organization_id=org, register=Register.TRAINING) \
            .select_related('updated_by').first()
        return Response({
            'summary': attention(org),
            'counts': {
                'employees': Employee.objects.filter(organization_id=org, roster_status=RosterStatus.ACTIVE).count(),
                'competencies': CompetenceRequirement.objects.filter(organization_id=org, is_active=True).count(),
                'plan': TrainingSession.objects.filter(organization_id=org, programme_year=year).count(),
            },
            'year': year,
            'control': control_data(control, Register.TRAINING),
        })


class MatrixView(APIView):
    """GET /training/matrix/: the Live Assessment — active employees × competencies."""
    permission_classes = [MatrixPermission]

    def get(self, request):
        data = matrix(request.user.organization_id)
        return Response({
            'requirements': [requirement_stub(r) for r in data['requirements']],
            'employees': [employee_stub(e) for e in data['employees']],
            'cells': {str(e.id): {str(r.id): compact(data['cells'][(e.id, r.id)]) for r in data['requirements']}
                      for e in data['employees']},
        })


class AttentionView(APIView):
    permission_classes = [MatrixPermission]

    def get(self, request):
        return Response(attention(request.user.organization_id))


# ── Competencies ────────────────────────────────────────────────────────────────

class RequirementSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    levels = serializers.DictField(child=serializers.ChoiceField(choices=['M', 'C', 'A']), required=False, write_only=True)

    class Meta:
        model = CompetenceRequirement
        fields = ['id', 'code', 'name', 'category', 'category_display', 'criteria', 'basis', 'critical',
                  'validity_months', 'in_programme', 'is_active', 'levels']
        read_only_fields = ['id', 'category_display']

    def validate_levels(self, value):
        org = self.context['request'].user.organization_id
        roles = {str(r.id): r for r in JobRole.objects.filter(organization_id=org, pk__in=list(value))}
        if len(roles) != len(value):
            raise serializers.ValidationError('Job role not found.')
        return {roles[k]: v for k, v in value.items()}


def requirement_data(req: CompetenceRequirement, levels: dict) -> dict:
    return {**RequirementSerializer(req).data, 'levels': levels.get(req.id, {})}


def all_levels(org) -> dict:
    out = {}
    for link in RoleRequirement.objects.filter(organization_id=org):
        out.setdefault(link.requirement_id, {})[str(link.job_role_id)] = link.level
    return out


class RequirementViewSet(viewsets.GenericViewSet):
    """The competency catalogue and the role matrix. The HSE Manager maintains them."""
    permission_classes = [RequirementPermission]
    serializer_class = RequirementSerializer
    pagination_class = None

    def get_queryset(self):
        return CompetenceRequirement.objects.filter(organization_id=self.request.user.organization_id)

    def list(self, request):
        org = request.user.organization_id
        levels = all_levels(org)
        roles = JobRole.objects.filter(organization_id=org, is_active=True).order_by('name')
        used = {rid for lv in levels.values() for rid in lv}
        return Response({
            'requirements': [requirement_data(r, levels) for r in self.get_queryset()],
            'roles': [{'id': str(r.id), 'name': r.name} for r in roles if str(r.id) in used or not used],
        })

    def create(self, request):
        serializer = RequirementSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: RequirementService.save(
            organization_id=request.user.organization_id, data=serializer.validated_data, by=request.user,
        ))
        return error or Response(requirement_data(result, all_levels(request.user.organization_id)),
                                 status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        requirement = self.get_object()
        serializer = RequirementSerializer(requirement, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: RequirementService.save(
            organization_id=request.user.organization_id, data=serializer.validated_data, by=request.user,
            requirement=requirement,
        ))
        return error or Response(requirement_data(result, all_levels(request.user.organization_id)))

    def destroy(self, request, pk=None):
        result, error = service_call(lambda: RequirementService.remove(requirement=self.get_object(), by=request.user))
        return error or Response({'result': result})


# ── Employees ───────────────────────────────────────────────────────────────────

class EmployeeSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Employee
        fields = ['employee_id', 'name', 'job_role', 'previous_role', 'roster_status', 'duties_location', 'user']
        extra_kwargs = {'employee_id': {'required': False, 'allow_blank': True},
                        'user': {'required': False, 'allow_null': False}}


def profile_data(e: Employee) -> dict:
    rows = worker_profile(e)
    authorizations = TaskAuthorization.objects.filter(employee=e) \
        .select_related('requirement', 'employee', 'employee__job_role').order_by('is_superseded', '-authorized_on')
    return {
        'employee': employee_data(e, sum(1 for r in rows if r['cell'].status in ('gap', 'expired'))),
        'requirements': [
            {'requirement': requirement_stub(row['requirement']), 'cell': row['cell'].as_dict(),
             'action_due': row['record'].action_due if row['record'] else None,
             'gap_action': row['record'].gap_action if row['record'] else ''}
            for row in sorted(rows, key=lambda r: r['requirement'].name.lower())
        ],
        'authorizations': [authorization_data(a) for a in authorizations],
    }


def _employee(request, pk):
    """The employee, if the viewer may see their record: their own, or matrix viewers in the organization."""
    e = Employee.objects.filter(organization_id=request.user.organization_id, pk=pk) \
        .select_related('job_role', 'user', 'invited_by').first()
    if e is None or (e.user_id != request.user.id and not sees_matrix(request.user)):
        return None
    return e


class EmployeeViewSet(viewsets.GenericViewSet):
    permission_classes = [KeeperPermission]
    pagination_class = None

    def get_queryset(self):
        return Employee.objects.filter(organization_id=self.request.user.organization_id) \
            .select_related('job_role', 'user', 'invited_by')

    def list(self, request):
        from .services import gaps
        counts = {}
        for e, _, _ in gaps(request.user.organization_id):
            counts[e.id] = counts.get(e.id, 0) + 1
        return Response([employee_data(e, counts.get(e.id, 0)) for e in self.get_queryset()])

    def retrieve(self, request, pk=None):
        return Response(profile_data(self.get_object()))

    def create(self, request):
        serializer = EmployeeSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: EmployeeService.save(
            organization_id=request.user.organization_id, data=serializer.validated_data, by=request.user))
        return error or Response(employee_data(result), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        employee = self.get_object()
        serializer = EmployeeSerializer(employee, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: EmployeeService.save(
            organization_id=request.user.organization_id, data=serializer.validated_data, by=request.user,
            employee=employee))
        return error or Response(profile_data(result))

    def destroy(self, request, pk=None):
        result, error = service_call(lambda: EmployeeService.remove(employee=self.get_object(), by=request.user))
        return error or Response({'result': result})

    @action(detail=False, methods=['get'])
    def logins(self, request):
        """Members of the organization with a login that is not linked to an employee yet."""
        from apps.accounts.models import User
        linked = Employee.objects.exclude(user=None).values_list('user_id', flat=True)
        users = User.objects.filter(organization_id=request.user.organization_id, is_active=True) \
            .exclude(pk__in=linked).order_by('first_name', 'last_name')
        return Response([{'id': str(u.id), 'name': u.full_name, 'email': u.email} for u in users])

    @action(detail=True, methods=['post'])
    def invite(self, request, pk=None):
        employee = self.get_object()
        result, error = service_call(lambda: EmployeeService.invite(
            employee=employee, email=str(request.data.get('email', '')), by=request.user))
        if error:
            return error
        employee, link, sent = result
        return Response({**profile_data(employee), 'invite_link': link, 'email_sent': sent})

    @action(detail=True, methods=['post'])
    def resend(self, request, pk=None):
        employee = self.get_object()
        result, error = service_call(lambda: EmployeeService.resend(employee=employee, by=request.user))
        if error:
            return error
        link, sent = result
        return Response({'invite_link': link, 'email_sent': sent})


class EmployeeProfileView(APIView):
    """GET /training/employees/<id>/profile/: the Individual Profile — own record, or any for matrix viewers."""
    permission_classes = [requires(read=None)]

    def get(self, request, pk):
        e = _employee(request, pk)
        if e is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(profile_data(e))


class MyTrainingView(APIView):
    """GET /training/me/: the signed-in member's own Individual Profile."""
    permission_classes = [requires(read=None)]

    def get(self, request):
        e = employee_for_user(request.user)
        if e is None:
            return Response({'employee': None, 'requirements': [], 'authorizations': []})
        return Response(profile_data(e))


# ── Records ─────────────────────────────────────────────────────────────────────

class CompletionSerializer(serializers.Serializer):
    completed_on = serializers.DateField()
    evidence_reference = serializers.CharField(required=False, allow_blank=True, default='')
    valid_until = serializers.DateField(required=False, allow_null=True)
    file = serializers.FileField(required=False)


class AssessmentSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=CompetenceState.choices)
    assessed_on = serializers.DateField(required=False, allow_null=True)
    assessor_name = serializers.CharField(required=False, allow_blank=True, default='')
    method = serializers.ChoiceField(choices=AssessmentMethod.choices, required=False, allow_blank=True)
    assessment_notes = serializers.CharField(required=False, allow_blank=True)
    gap_action = serializers.CharField(required=False, allow_blank=True)
    action_owner = serializers.CharField(required=False, allow_blank=True)
    action_due = serializers.DateField(required=False, allow_null=True)
    restrictions = serializers.CharField(required=False, allow_blank=True)
    file = serializers.FileField(required=False)


class RecordView(APIView):
    """
    GET  /training/employees/<e>/requirements/<req>/          the record and its history
    POST /training/employees/<e>/requirements/<req>/<step>/   completion | assessment | restrictions | applicability
    """
    permission_classes = [requires(read=None, write=Capability.TRAINING_MAINTAIN)]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _load(self, request, employee_id, requirement_id):
        employee = _employee(request, employee_id)
        requirement = CompetenceRequirement.objects.filter(
            organization_id=request.user.organization_id, pk=requirement_id,
        ).first()
        return employee, requirement

    def _detail(self, employee, requirement):
        record = CompetenceRecord.objects.filter(employee=employee, requirement=requirement).select_related(
            'completion_session', 'updated_by',
        ).first()
        applies = applicability(employee).get(requirement.id)
        override = WorkerApplicability.objects.filter(employee=employee, requirement=requirement).first()
        return Response({
            'employee': employee_stub(employee),
            'requirement': {**requirement_stub(requirement), 'criteria': requirement.criteria, 'basis': requirement.basis},
            'cell': evaluate(requirement, record, applies).as_dict(),
            'override': {'applies': override.applies, 'reason': override.reason} if override else None,
            'record': record_detail(record),
        })

    def get(self, request, employee_id, requirement_id):
        employee, requirement = self._load(request, employee_id, requirement_id)
        if employee is None or requirement is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        return self._detail(employee, requirement)

    def post(self, request, employee_id, requirement_id, step):
        employee, requirement = self._load(request, employee_id, requirement_id)
        if employee is None or requirement is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        org, by = request.user.organization_id, request.user
        common = {'organization_id': org, 'employee': employee, 'requirement': requirement, 'by': by}
        if step == 'completion':
            s = CompletionSerializer(data=request.data)
            s.is_valid(raise_exception=True)
            call = lambda: RecordService.record_completion(**common, **s.validated_data)  # noqa: E731
        elif step == 'assessment':
            s = AssessmentSerializer(data=request.data)
            s.is_valid(raise_exception=True)
            data = dict(s.validated_data)
            file = data.pop('file', None)
            call = lambda: RecordService.record_assessment(**common, data=data, file=file)  # noqa: E731
        elif step == 'restrictions':
            call = lambda: RecordService.set_restrictions(**common, restrictions=str(request.data.get('restrictions', '')))  # noqa: E731
        elif step == 'applicability':
            applies = request.data.get('applies') or None
            if applies not in (None, WorkerApplicability.APPLIES, WorkerApplicability.NOT_APPLICABLE):
                return Response({'detail': 'Unknown applicability.'}, status=status.HTTP_400_BAD_REQUEST)
            call = lambda: RecordService.set_applicability(**common, applies=applies, reason=str(request.data.get('reason', '')))  # noqa: E731
        else:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        _, error = service_call(call)
        return error or self._detail(employee, requirement)


def _file_response(field, name):
    response = FileResponse(field.open('rb'), filename=name,
                            content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream')
    response['Cache-Control'] = 'private, no-store'
    return response


class EvidenceFileView(APIView):
    """Evidence attached to a record's history: the employee themselves or matrix viewers."""
    permission_classes = [requires(read=None)]

    def get(self, request, event_id):
        event = CompetenceEvent.objects.filter(organization_id=request.user.organization_id, pk=event_id) \
            .select_related('record').first()
        if event is None or not event.file or _employee(request, event.record.employee_id) is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        return _file_response(event.file, event.file_name)


# ── Task authorization ──────────────────────────────────────────────────────────

class AuthorizationSerializer(serializers.Serializer):
    employee = serializers.UUIDField()
    requirement = serializers.UUIDField()
    scope = serializers.CharField(allow_blank=True)
    decision = serializers.ChoiceField(choices=Decision.choices)
    approver = serializers.CharField(allow_blank=True)
    authorized_on = serializers.DateField()
    review_due = serializers.DateField(required=False, allow_null=True)
    restrictions = serializers.CharField(required=False, allow_blank=True)
    file = serializers.FileField(required=False)


class AuthorizationViewSet(viewsets.GenericViewSet):
    """Operations' authorizations of independent work (HSP-720 §8), shown on the employee's profile."""
    permission_classes = [KeeperPermission]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = None

    def get_queryset(self):
        return TaskAuthorization.objects.filter(organization_id=self.request.user.organization_id) \
            .select_related('employee', 'employee__job_role', 'requirement')

    def list(self, request):
        qs = self.get_queryset()
        if request.query_params.get('employee'):
            qs = qs.filter(employee_id=request.query_params['employee'])
        return Response([authorization_data(a) for a in qs])

    def retrieve(self, request, pk=None):
        return Response(authorization_data(self.get_object(), detail=True))

    def create(self, request):
        s = AuthorizationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        org = request.user.organization_id
        employee = get_object_or_404(Employee, organization_id=org, pk=data.pop('employee'))
        requirement = get_object_or_404(CompetenceRequirement, organization_id=org, pk=data.pop('requirement'))
        file = data.pop('file', None)
        result, error = service_call(lambda: AuthorizationService.record(
            organization_id=org, employee=employee, requirement=requirement, data=data, by=request.user, file=file))
        return error or Response(authorization_data(result, detail=True), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def file(self, request, pk=None):
        a = self.get_object()
        if not a.file:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        return _file_response(a.file, a.file_name)


# ── Sessions (plan and delivery) ────────────────────────────────────────────────

class SessionWriteSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    requirements = serializers.PrimaryKeyRelatedField(many=True, queryset=CompetenceRequirement.objects.all())
    invitees = serializers.PrimaryKeyRelatedField(many=True, queryset=Employee.objects.all(), required=False)
    status = serializers.ChoiceField(choices=SessionStatus.choices, required=False)

    class Meta:
        model = TrainingSession
        fields = ['title', 'requirements', 'intended_outcome', 'planned_date', 'location', 'method', 'trainer_name',
                  'trainer_competence', 'invitees', 'programme_year', 'target_group', 'budget', 'evidence', 'status']
        extra_kwargs = {'planned_date': {'required': False}}


class HeldSerializer(serializers.Serializer):
    actual_date = serializers.DateField()
    follow_up_date = serializers.DateField(required=False, allow_null=True)
    attendance = serializers.DictField(child=serializers.CharField())


class EffectivenessSerializer(serializers.Serializer):
    result = serializers.CharField()
    note = serializers.CharField(allow_blank=True)
    evaluated_on = serializers.DateField()


class SessionViewSet(viewsets.GenericViewSet):
    """The training plan (Plan Register) and delivery record."""
    permission_classes = [KeeperPermission]

    def get_queryset(self):
        qs = TrainingSession.objects.filter(organization_id=self.request.user.organization_id).prefetch_related('requirements')
        params = self.request.query_params
        if params.get('year'):
            qs = qs.filter(programme_year=params['year'])
        if params.getlist('status'):
            qs = qs.filter(status__in=[v for s in params.getlist('status') for v in s.split(',')])
        return qs

    def list(self, request):
        sessions = [session_data(s) for s in self.get_queryset()]
        return Response({'results': sessions, 'count': len(sessions), 'years': plan_years(request.user.organization_id)})

    def retrieve(self, request, pk=None):
        return Response(session_data(self.get_object(), detail=True))

    def create(self, request):
        serializer = SessionWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: SessionService.create(
            organization_id=request.user.organization_id, data=serializer.validated_data, by=request.user,
        ))
        return error or Response(session_data(result, detail=True), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        session = self.get_object()
        serializer = SessionWriteSerializer(session, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: SessionService.update(session=session, data=serializer.validated_data, by=request.user))
        return error or Response(session_data(result, detail=True))

    def destroy(self, request, pk=None):
        result, error = service_call(lambda: SessionService.remove(session=self.get_object(), by=request.user))
        return error or Response({'result': result})

    @action(detail=True, methods=['post'])
    def held(self, request, pk=None):
        session = self.get_object()
        s = HeldSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        result, error = service_call(lambda: SessionService.mark_held(
            session=session, actual_date=s.validated_data['actual_date'], attendance=s.validated_data['attendance'],
            follow_up_date=s.validated_data.get('follow_up_date'), by=request.user,
        ))
        return error or Response(session_data(result, detail=True))

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        session = self.get_object()
        result, error = service_call(lambda: SessionService.cancel(
            session=session, reason=str(request.data.get('reason', '')), by=request.user,
        ))
        return error or Response(session_data(result, detail=True))

    @action(detail=True, methods=['post'])
    def effectiveness(self, request, pk=None):
        session = self.get_object()
        s = EffectivenessSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        result, error = service_call(lambda: SessionService.record_effectiveness(session=session, by=request.user, **s.validated_data))
        return error or Response(session_data(result, detail=True))

    @action(detail=False, methods=['get'], url_path='gap-candidates')
    def gap_candidates(self, request):
        requirement = get_object_or_404(CompetenceRequirement, organization_id=request.user.organization_id,
                                        pk=request.query_params.get('requirement'))
        return Response([employee_stub(e) for e in SessionService.gap_candidates(request.user.organization_id, requirement)])


# ── Workbook export ─────────────────────────────────────────────────────

class WorkbookExportView(APIView):
    """GET /training/workbook/export/: GPS-HRF-720-004 from the app's records."""
    permission_classes = [MatrixPermission]

    def get(self, request):
        content = workbook.export_720_004(request.user.organization_id)
        name = 'GPS-HRF-720-004_Competence_Training_Management.xlsx'
        response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="{name}"'
        return response
