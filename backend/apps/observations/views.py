from datetime import date

from django.db.models import Count
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.core.permissions import CapabilityPermission, requires
from .constants import PIStatus
from .models import Issue, PITarget, PotentialIncident
from .serializers import (
    AcceptSerializer, IssueCreateSerializer, IssueDetailSerializer, IssueListSerializer, IssueStubSerializer,
    PICreateSerializer, PIDetailSerializer, PIListSerializer, PIPhotoSerializer, PITargetCreateSerializer,
    PITargetSerializer, PhotoUploadSerializer, ReasonSerializer, RespondSerializer,
)
from .services import (
    IssueService, LeagueService, ObservationServiceError, PotentialIncidentService, ReviewPermissionError,
    TargetService, month_start,
)


def service_call(fn):
    """Run a service call, translating its errors to HTTP responses."""
    try:
        return fn(), None
    except ReviewPermissionError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except ObservationServiceError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def parse_month(value: str | None) -> date:
    if not value:
        return month_start(date.today())
    try:
        year, month = (int(part) for part in value.split('-'))
        return date(year, month, 1)
    except (TypeError, ValueError):
        raise ValidationError({'month': 'Use YYYY-MM.'})


class PIPermission(CapabilityPermission):
    """Read: members (row-level in get_queryset). Submit: incidents.report. Decisions: checked in the service."""
    read = None
    write = None

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if view.action == 'create':
            return request.user.has_capability(Capability.REPORT)
        return True


class PotentialIncidentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [PIPermission]
    throttle_scope = None  # set per action (photo uploads)

    def get_queryset(self):
        user = self.request.user
        qs = (
            PotentialIncident.objects.filter(organization_id=user.organization_id)
            .select_related('reported_by', 'site', 'issue', 'reviewed_by')
            .prefetch_related('photos')
        )
        # Without records.view_all, members see only their own reports.
        if not user.has_capability(Capability.RECORDS_VIEW_ALL) or self.request.query_params.get('mine'):
            qs = qs.filter(reported_by=user)
        params = self.request.query_params
        if params.get('status'):
            qs = qs.filter(status__in=params['status'].split(','))
        if params.get('month'):
            qs = qs.filter(credit_month=parse_month(params['month']))
        return qs

    def get_serializer_class(self):
        return PIListSerializer if self.action == 'list' else PIDetailSerializer

    def create(self, request):
        serializer = PICreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: PotentialIncidentService.submit(
            data=serializer.validated_data, reporter=request.user,
        ))
        if error:
            return error
        pi, created = result
        return Response(
            PIDetailSerializer(pi, context={'request': request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def _detail(self, pi):
        pi = PotentialIncident.objects.select_related('reported_by', 'site', 'issue', 'reviewed_by').get(pk=pi.pk)
        return Response(PIDetailSerializer(pi, context={'request': self.request}).data)

    @action(detail=True, methods=['post'], url_path='photos', parser_classes=[MultiPartParser, FormParser],
            throttle_classes=[ScopedRateThrottle], throttle_scope='uploads')
    def photos(self, request, pk=None):
        pi = self.get_object()
        serializer = PhotoUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: PotentialIncidentService.add_photo(
            pi=pi, file=serializer.validated_data['file'],
            client_upload_id=serializer.validated_data['client_upload_id'], uploaded_by=request.user,
        ))
        if error:
            return error
        photo, created = result
        return Response(
            PIPhotoSerializer(photo, context={'request': request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        pi = self.get_object()
        serializer = AcceptSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: PotentialIncidentService.accept(
            pi=pi, reviewer=request.user,
            issue=serializer.validated_data.get('issue'), note=serializer.validated_data['note'],
        ))
        return error or self._detail(result)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        pi = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: PotentialIncidentService.reject(
            pi=pi, reviewer=request.user, reason=serializer.validated_data['reason'],
        ))
        return error or self._detail(result)

    @action(detail=True, methods=['post'], url_path='request-info')
    def request_info(self, request, pk=None):
        pi = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: PotentialIncidentService.request_info(
            pi=pi, reviewer=request.user, question=serializer.validated_data['reason'],
        ))
        return error or self._detail(result)

    @action(detail=True, methods=['post'])
    def respond(self, request, pk=None):
        pi = self.get_object()
        serializer = RespondSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        response_text = data.pop('response')
        result, error = service_call(lambda: PotentialIncidentService.respond(
            pi=pi, reporter=request.user, response=response_text, updates=data,
        ))
        return error or self._detail(result)

    @action(detail=True, methods=['post'], url_path='reopen-review')
    def reopen_review(self, request, pk=None):
        pi = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: PotentialIncidentService.reopen_review(
            pi=pi, reviewer=request.user, reason=serializer.validated_data['reason'],
        ))
        return error or self._detail(result)

    @action(detail=True, methods=['get'], url_path='possible-duplicates')
    def possible_duplicates(self, request, pk=None):
        if not request.user.has_capability(Capability.OHS_MANAGE):
            return Response({'detail': 'Only the HSE Manager reviews reports.'}, status=status.HTTP_403_FORBIDDEN)
        pi = self.get_object()
        return Response(IssueStubSerializer(PotentialIncidentService.possible_duplicates(pi), many=True).data)

    @action(detail=False, methods=['get'], url_path='counts')
    def counts(self, request):
        """Review queue counts for HSE (attention badges)."""
        if not request.user.has_capability(Capability.RECORDS_VIEW_ALL):
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        rows = (
            PotentialIncident.objects.filter(organization_id=request.user.organization_id)
            .values('status').annotate(n=Count('id'))
        )
        by_status = {r['status']: r['n'] for r in rows}
        return Response({s: by_status.get(s, 0) for s in PIStatus.values})


class IssueViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                   viewsets.GenericViewSet):
    permission_classes = [requires(read=Capability.RECORDS_VIEW_ALL, write=Capability.OHS_MANAGE)]

    def get_queryset(self):
        qs = Issue.objects.filter(organization_id=self.request.user.organization_id).select_related('site')
        if self.request.query_params.get('status'):
            qs = qs.filter(status=self.request.query_params['status'])
        return qs

    def get_serializer_class(self):
        if self.action == 'create':
            return IssueCreateSerializer
        return IssueListSerializer if self.action == 'list' else IssueDetailSerializer

    def create(self, request):
        serializer = IssueCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        issue = IssueService.create(
            organization_id=request.user.organization_id, created_by=request.user, data=serializer.validated_data,
        )
        return Response(IssueDetailSerializer(issue).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        issue = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: IssueService.close(
            issue=issue, closed_by=request.user, note=serializer.validated_data['reason'],
        ))
        return error or Response(IssueDetailSerializer(result).data)

    @action(detail=True, methods=['post'])
    def reopen(self, request, pk=None):
        issue = self.get_object()
        result, error = service_call(lambda: IssueService.reopen(issue=issue, by=request.user))
        return error or Response(IssueDetailSerializer(result).data)


class LeagueView(APIView):
    """Company PI league for a month (?month=YYYY-MM). Every member can see it."""
    permission_classes = [requires(read=None)]

    def get(self, request):
        first = parse_month(request.query_params.get('month'))
        org_id = request.user.organization_id
        rows = LeagueService.rows(org_id, first)
        me = next((r for r in rows if r.user_id == str(request.user.id)), None)
        return Response({
            'summary': LeagueService.summary(org_id, first, rows),
            'rows': [r.__dict__ for r in rows],
            'me': me.__dict__ if me else None,
        })


class PITargetView(APIView):
    """Effective-dated PI targets. Members read; the HSE Manager schedules changes."""
    permission_classes = [requires(read=None, write=Capability.OHS_MANAGE)]

    def get(self, request):
        qs = PITarget.objects.filter(organization_id=request.user.organization_id).select_related('job_role')
        return Response(PITargetSerializer(qs, many=True).data)

    def post(self, request):
        serializer = PITargetCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result, error = service_call(lambda: TargetService.schedule(
            organization_id=request.user.organization_id, job_role=data.get('job_role'),
            monthly_target=data['monthly_target'], effective_from=data['effective_from'],
            created_by=request.user, note=data.get('note', ''),
        ))
        return error or Response(PITargetSerializer(result).data, status=status.HTTP_201_CREATED)
