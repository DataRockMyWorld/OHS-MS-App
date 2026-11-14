import mimetypes

from django.contrib.auth import get_user_model
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.accounts.models import JobRole
from apps.accounts.services import AccessService
from apps.core.permissions import CapabilityPermission, requires
from apps.core.serializers import TenantScopedSerializerMixin
from .constants import AssessmentMethod, CompetenceState
from .models import CompetenceEvent, CompetenceRecord, CompetenceRequirement, TrainingSession, WorkerApplicability
from .services import (
    RecordService, RequirementService, SessionService, TrainingPermissionError, TrainingServiceError, applicability,
    attention, evaluate, matrix, worker_profile,
)

User = get_user_model()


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


class SessionPermission(MatrixPermission):
    write = Capability.TRAINING_MAINTAIN


# ── Serializers ─────────────────────────────────────────────────────────────────

class RequirementSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    job_roles = serializers.PrimaryKeyRelatedField(many=True, queryset=JobRole.objects.all(), required=False)

    class Meta:
        model = CompetenceRequirement
        fields = ['id', 'name', 'kind', 'kind_display', 'criteria', 'source', 'requires_assessment',
                  'requires_authorization', 'critical', 'validity_months', 'job_roles', 'is_active']
        read_only_fields = ['id', 'kind_display']


def requirement_stub(req: CompetenceRequirement) -> dict:
    return {'id': str(req.id), 'name': req.name, 'kind': req.kind, 'kind_display': req.get_kind_display(),
            'requires_assessment': req.requires_assessment, 'requires_authorization': req.requires_authorization,
            'critical': req.critical, 'validity_months': req.validity_months}


def record_detail(record: CompetenceRecord | None) -> dict | None:
    if record is None:
        return None
    return {
        'completed_on': record.completed_on, 'evidence_reference': record.evidence_reference,
        'completion_session': record.completion_session.reference_number if record.completion_session else None,
        'valid_until': record.valid_until, 'competence_state': record.competence_state,
        'competence_state_display': record.get_competence_state_display(), 'assessed_on': record.assessed_on,
        'assessor_name': record.assessor_name, 'assessment_method': record.assessment_method,
        'assessment_notes': record.assessment_notes, 'gap_action': record.gap_action,
        'action_owner': record.action_owner, 'action_due': record.action_due, 'restrictions': record.restrictions,
        'authorized_on': record.authorized_on, 'authorized_by_name': record.authorized_by_name,
        'authorization_scope': record.authorization_scope,
        'updated_by': record.updated_by.full_name if record.updated_by else None, 'updated_at': record.updated_at,
        'events': [
            {'id': str(e.id), 'kind': e.kind, 'kind_display': e.get_kind_display(), 'summary': e.summary,
             'file_name': e.file_name, 'has_file': bool(e.file), 'actor': e.actor.full_name, 'created_at': e.created_at}
            for e in record.events.select_related('actor')
        ],
    }


def person(user) -> dict:
    return {'id': str(user.id), 'full_name': user.full_name}


class SessionWriteSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    requirements = serializers.PrimaryKeyRelatedField(many=True, queryset=CompetenceRequirement.objects.all())
    invitees = serializers.PrimaryKeyRelatedField(many=True, queryset=User.objects.all(), required=False)

    class Meta:
        model = TrainingSession
        fields = ['title', 'requirements', 'intended_outcome', 'planned_date', 'location', 'method', 'trainer_name',
                  'trainer_competence', 'invitees']


def session_data(s: TrainingSession, detail: bool = False) -> dict:
    attendees = list(s.attendees.select_related('user'))
    data = {
        'id': str(s.id), 'reference_number': s.reference_number, 'title': s.title, 'planned_date': s.planned_date,
        'actual_date': s.actual_date, 'status': s.status, 'status_display': s.get_status_display(),
        'requirements': [requirement_stub(r) for r in s.requirements.all()],
        'invited': len(attendees), 'attended': sum(1 for a in attendees if a.attendance == 'attended'),
        'effectiveness': s.effectiveness, 'effectiveness_display': s.get_effectiveness_display(),
        'follow_up_date': s.follow_up_date, 'trainer_name': s.trainer_name,
    }
    if detail:
        data.update({
            'intended_outcome': s.intended_outcome, 'location': s.location, 'method': s.method,
            'trainer_competence': s.trainer_competence, 'effectiveness_note': s.effectiveness_note,
            'evaluated_on': s.evaluated_on, 'cancel_reason': s.cancel_reason, 'created_by': s.created_by.full_name,
            'attendees': [{'user': person(a.user), 'attendance': a.attendance, 'note': a.note} for a in attendees],
        })
    return data


# ── Views ───────────────────────────────────────────────────────────────────────

class RequirementViewSet(viewsets.GenericViewSet):
    """Competence requirements and the roles that need them. The HSE Manager defines them."""
    permission_classes = [RequirementPermission]
    serializer_class = RequirementSerializer
    pagination_class = None

    def get_queryset(self):
        return CompetenceRequirement.objects.filter(organization_id=self.request.user.organization_id).prefetch_related('job_roles')

    def list(self, request):
        return Response(RequirementSerializer(self.get_queryset(), many=True).data)

    def create(self, request):
        serializer = RequirementSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: RequirementService.save(
            organization_id=request.user.organization_id, data=serializer.validated_data, by=request.user,
        ))
        return error or Response(RequirementSerializer(result).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        requirement = self.get_object()
        serializer = RequirementSerializer(requirement, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: RequirementService.save(
            organization_id=request.user.organization_id, data=serializer.validated_data, by=request.user,
            requirement=requirement,
        ))
        return error or Response(RequirementSerializer(result).data)

    @action(detail=False, methods=['post'])
    def starter(self, request):
        result, error = service_call(lambda: RequirementService.add_starter_set(
            organization_id=request.user.organization_id, by=request.user,
        ))
        return error or Response({'created': result})


class MatrixView(APIView):
    """GET /training/matrix/?job_role=<id>: workers holding the role × its requirements."""
    permission_classes = [MatrixPermission]

    def get(self, request):
        role = get_object_or_404(JobRole, organization_id=request.user.organization_id, pk=request.query_params.get('job_role'))
        data = matrix(request.user.organization_id, role)
        return Response({
            'job_role': {'id': str(role.id), 'name': role.name},
            'requirements': [requirement_stub(r) for r in data['requirements']],
            'workers': [person(w) for w in data['workers']],
            'cells': data['cells'],
        })


class AttentionView(APIView):
    permission_classes = [MatrixPermission]

    def get(self, request):
        return Response(attention(request.user.organization_id))


def _worker(request, user_id):
    """The worker, if the viewer may see their record: themselves, or matrix viewers in the same organization."""
    worker = User.objects.filter(organization_id=request.user.organization_id, pk=user_id).first()
    if worker is None or (worker.id != request.user.id and not sees_matrix(request.user)):
        return None
    return worker


class WorkerProfileView(APIView):
    """A worker's requirements and status — their own 'My training', or any worker for matrix viewers."""
    permission_classes = [requires(read=None)]

    def get(self, request, user_id):
        worker = _worker(request, user_id)
        if worker is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        role = AccessService.job_role_on(worker, timezone.localdate())
        return Response({
            'worker': person(worker), 'job_role': role.name if role else None,
            'requirements': [
                {'requirement': requirement_stub(row['requirement']), 'cell': row['cell'].as_dict(),
                 'authorization_scope': row['record'].authorization_scope if row['record'] else '',
                 'action_due': row['record'].action_due if row['record'] else None}
                for row in worker_profile(worker)
            ],
        })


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


class AuthorizationSerializer(serializers.Serializer):
    authorized_by_name = serializers.CharField(allow_blank=True)
    authorized_on = serializers.DateField()
    scope = serializers.CharField(allow_blank=True)
    file = serializers.FileField(required=False)


class RecordView(APIView):
    """
    GET  /training/workers/<user>/requirements/<req>/          the record and its history
    POST /training/workers/<user>/requirements/<req>/<step>/   completion | assessment | authorize | revoke
                                                               | restrictions | applicability
    """
    permission_classes = [requires(read=None, write=Capability.TRAINING_MAINTAIN)]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _load(self, request, user_id, requirement_id):
        worker = _worker(request, user_id)
        requirement = CompetenceRequirement.objects.filter(
            organization_id=request.user.organization_id, pk=requirement_id,
        ).first()
        return worker, requirement

    def _detail(self, worker, requirement):
        record = CompetenceRecord.objects.filter(user=worker, requirement=requirement).select_related(
            'completion_session', 'updated_by',
        ).first()
        applies = applicability(worker).get(requirement.id)
        override = WorkerApplicability.objects.filter(user=worker, requirement=requirement).first()
        return Response({
            'worker': person(worker), 'requirement': {**requirement_stub(requirement), 'criteria': requirement.criteria,
                                                      'source': requirement.source},
            'cell': evaluate(requirement, record, applies).as_dict(),
            'override': {'applies': override.applies, 'reason': override.reason} if override else None,
            'record': record_detail(record),
        })

    def get(self, request, user_id, requirement_id):
        worker, requirement = self._load(request, user_id, requirement_id)
        if worker is None or requirement is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        return self._detail(worker, requirement)

    def post(self, request, user_id, requirement_id, step):
        worker, requirement = self._load(request, user_id, requirement_id)
        if worker is None or requirement is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        org, by = request.user.organization_id, request.user
        common = {'organization_id': org, 'user': worker, 'requirement': requirement, 'by': by}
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
        elif step == 'authorize':
            s = AuthorizationSerializer(data=request.data)
            s.is_valid(raise_exception=True)
            call = lambda: RecordService.authorize(**common, **s.validated_data)  # noqa: E731
        elif step == 'revoke':
            call = lambda: RecordService.revoke(**common, reason=str(request.data.get('reason', '')))  # noqa: E731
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
        return error or self._detail(worker, requirement)


class EvidenceFileView(APIView):
    """Evidence attached to a record's history: the worker themselves or matrix viewers."""
    permission_classes = [requires(read=None)]

    def get(self, request, event_id):
        event = CompetenceEvent.objects.filter(organization_id=request.user.organization_id, pk=event_id).select_related('record').first()
        if event is None or not event.file or _worker(request, event.record.user_id) is None:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        response = FileResponse(event.file.open('rb'), filename=event.file_name,
                                content_type=mimetypes.guess_type(event.file_name)[0] or 'application/octet-stream')
        response['Cache-Control'] = 'private, no-store'
        return response


class HeldSerializer(serializers.Serializer):
    actual_date = serializers.DateField()
    follow_up_date = serializers.DateField(required=False, allow_null=True)
    attendance = serializers.DictField(child=serializers.CharField())


class EffectivenessSerializer(serializers.Serializer):
    result = serializers.CharField()
    note = serializers.CharField(allow_blank=True)
    evaluated_on = serializers.DateField()


class SessionViewSet(viewsets.GenericViewSet):
    """The Training Plan and Tracker."""
    permission_classes = [SessionPermission]

    def get_queryset(self):
        qs = TrainingSession.objects.filter(organization_id=self.request.user.organization_id).prefetch_related('requirements')
        if self.request.query_params.get('status'):
            qs = qs.filter(status__in=self.request.query_params['status'].split(','))
        return qs

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([session_data(s) for s in page])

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
        return Response([person(w) for w in SessionService.gap_candidates(request.user.organization_id, requirement)])
