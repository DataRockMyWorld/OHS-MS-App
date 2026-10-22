import logging
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter

from .models import CorrectiveAction, EffectivenessReview
from .serializers import (
    CAListSerializer,
    CADetailSerializer,
    CACreateSerializer,
    CAUpdateSerializer,
    CAStatusHistorySerializer,
    CATransitionSerializer,
    EffectivenessReviewSerializer,
    EffectivenessReviewCreateSerializer,
    CAStatsSerializer,
    ExternalNotificationSerializer,
    ExternalNotificationCreateSerializer,
    SiteVerificationSerializer,
    SiteVerificationCreateSerializer,
)
from apps.accounts.capabilities import Capability
from apps.core.permissions import HasCapability
from .permissions import CAPermission, IsOrgAdminOrAbove
from .filters import CAFilter
from .services import (
    CorrectiveActionService,
    CAServiceError,
    InvalidStatusTransitionError,
    TransitionPermissionError,
    EffectivenessReviewError,
)

logger = logging.getLogger(__name__)
User = get_user_model()


class CorrectiveActionViewSet(viewsets.ModelViewSet):
    """
    Full CRUD + custom actions for the CorrectiveAction resource.
    All queries are automatically tenant-scoped to request.user.organization.
    """
    permission_classes = [IsAuthenticated, CAPermission]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = CAFilter
    ordering_fields = ['created_at', 'target_date', 'status', 'priority', 'reference_number']
    ordering = ['-created_at']
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        user = self.request.user

        qs = (
            CorrectiveAction.objects
            .filter(organization=user.organization, is_deleted=False)
            .select_related(
                'assigned_to',
                'created_by',
                'closed_by',
                'source_investigation',
                'source_incident',
                'follow_up_owner',
            )
            .annotate(
                _effectiveness_review_count=Count('effectiveness_reviews', distinct=True),
            )
        )
        # Without records.view_all (GPS staff), members see only actions
        # assigned to them or raised by them.
        if not user.has_capability(Capability.RECORDS_VIEW_ALL):
            qs = qs.filter(Q(assigned_to=user) | Q(created_by=user) | Q(follow_up_owner=user))
        return qs

    def get_serializer_class(self):
        if self.action == 'list':
            return CAListSerializer
        if self.action == 'create':
            return CACreateSerializer
        if self.action in ('update', 'partial_update'):
            return CAUpdateSerializer
        return CADetailSerializer

    def perform_create(self, serializer):
        ca = CorrectiveActionService.create_ca(
            data=serializer.validated_data,
            created_by=self.request.user,
        )
        serializer.instance = ca

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        detail_serializer = CADetailSerializer(
            serializer.instance,
            context=self.get_serializer_context(),
        )
        return Response(detail_serializer.data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        # Editing never moves the status: completion, verification and closure
        # are explicit transitions.
        super().partial_update(request, *args, **kwargs)
        instance = self.get_object()
        return Response(
            CADetailSerializer(instance, context=self.get_serializer_context()).data
        )

    def perform_destroy(self, instance):
        CorrectiveActionService.soft_delete(
            ca=instance,
            deleted_by=self.request.user,
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if not IsOrgAdminOrAbove().has_permission(request, self):
            return Response(
                {'detail': 'Only Organization Admins can delete corrective actions.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ── Custom actions ──────────────────────────────────────────────────────────

    @action(
        detail=True,
        methods=['post'],
        url_path='transition',
        permission_classes=[IsAuthenticated, CAPermission],
    )
    def transition(self, request, pk=None):
        """Transition corrective action status."""
        ca = self.get_object()
        serializer = CATransitionSerializer(
            data=request.data,
            context={'ca': ca, 'request': request},
        )
        serializer.is_valid(raise_exception=True)

        try:
            ca = CorrectiveActionService.transition_status(
                ca=ca,
                new_status=serializer.validated_data['new_status'],
                changed_by=request.user,
                comment=serializer.validated_data.get('comment', ''),
            )
        except TransitionPermissionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except InvalidStatusTransitionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            CADetailSerializer(ca, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=['get'], url_path='history')
    def history(self, request, pk=None):
        """Return the full status audit trail."""
        ca = self.get_object()
        qs = ca.status_history.select_related('changed_by').all()
        return Response(
            CAStatusHistorySerializer(qs, many=True, context=self.get_serializer_context()).data
        )

    # ── Effectiveness reviews ───────────────────────────────────────────────────

    @action(detail=True, methods=['get', 'post'], url_path='effectiveness-reviews')
    def effectiveness_reviews(self, request, pk=None):
        ca = self.get_object()

        if request.method == 'GET':
            qs = ca.effectiveness_reviews.select_related('reviewer').all()
            return Response(
                EffectivenessReviewSerializer(
                    qs, many=True, context=self.get_serializer_context()
                ).data
            )

        # POST — add a review (HSE only; enforced in the service)
        serializer = EffectivenessReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            CorrectiveActionService.add_effectiveness_review(
                ca=ca,
                data=serializer.validated_data,
                reviewer=request.user,
            )
        except TransitionPermissionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except EffectivenessReviewError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        ca.refresh_from_db()
        return Response(
            CADetailSerializer(ca, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    # ── External actions: notifications and site verification ────────────────

    def _record(self, request, *, create_serializer, service_call):
        ca = self.get_object()
        serializer = create_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            service_call(ca, serializer.validated_data, request.user)
        except TransitionPermissionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except CAServiceError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        ca.refresh_from_db()
        return Response(
            CADetailSerializer(ca, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['get', 'post'], url_path='external-notifications')
    def external_notifications(self, request, pk=None):
        """Evidence that the external party was told. Never changes the status."""
        if request.method == 'GET':
            qs = self.get_object().external_notifications.select_related('recorded_by')
            return Response(ExternalNotificationSerializer(qs, many=True).data)
        return self._record(
            request,
            create_serializer=ExternalNotificationCreateSerializer,
            service_call=lambda ca, data, user: CorrectiveActionService.record_external_notification(
                ca=ca, data=data, recorded_by=user,
            ),
        )

    @action(detail=True, methods=['get', 'post'], url_path='site-verifications')
    def site_verifications(self, request, pk=None):
        """GPS site visit; a confirmed correction completes an external action."""
        if request.method == 'GET':
            qs = self.get_object().site_verifications.select_related('verified_by')
            return Response(SiteVerificationSerializer(qs, many=True).data)
        return self._record(
            request,
            create_serializer=SiteVerificationCreateSerializer,
            service_call=lambda ca, data, user: CorrectiveActionService.record_site_verification(
                ca=ca, data=data, verified_by=user,
            ),
        )

    # ── Stats ───────────────────────────────────────────────────────────────────

    @action(
        detail=False, methods=['get'], url_path='stats',
        # Organization-wide counts: not for members who only see their own records.
        permission_classes=[HasCapability.of(Capability.RECORDS_VIEW_ALL)],
    )
    def stats(self, request):
        """Return aggregate corrective action statistics for the current organization."""
        data = CorrectiveActionService.get_organization_stats(request.user.organization_id)
        return Response(CAStatsSerializer(data).data)
