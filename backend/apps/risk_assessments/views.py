from datetime import timedelta

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.context.models import ContextEvent
from apps.context.serializers import event_data
from apps.context.services import matrix
from apps.context.views import RegisterPermission, service_call
from apps.core.permissions import requires
from .constants import REVIEW_DUE_SOON_DAYS
from .models import Hazard, HazardAssessment, HiraReview, ValidationAction
from .serializers import (
    AssessmentWriteSerializer, HazardWriteSerializer, ReviewSerializer, ValidationWriteSerializer, VerifySerializer,
    assessment_data, hazard_data, review_data, validation_data,
)
from .services import (
    attention, delete_hazard, incomplete_q, live_hazards, save_assessment, save_hazard, save_review, save_validation,
    verify_controls,
)


class AssessmentViewSet(viewsets.GenericViewSet):
    """Assessment areas (the workbook's sheets)."""
    permission_classes = [RegisterPermission]
    pagination_class = None

    def get_queryset(self):
        return HazardAssessment.objects.filter(organization_id=self.request.user.organization_id, is_deleted=False)

    def list(self, request):
        # Aggregation drops Meta.ordering, so order explicitly (workbook sheet order).
        counted = (self.get_queryset().annotate(n=Count('hazards', filter=Q(hazards__is_deleted=False)))
                   .order_by('position', 'title'))
        return Response([assessment_data(a, a.n) for a in counted])

    def _write(self, request, area=None):
        s = AssessmentWriteSerializer(data=request.data, partial=area is not None)
        s.is_valid(raise_exception=True)
        saved, error = service_call(lambda: save_assessment(organization_id=request.user.organization_id,
                                                            data=dict(s.validated_data), by=request.user, assessment=area))
        return error or Response(assessment_data(saved), status=status.HTTP_201_CREATED if area is None else 200)

    def create(self, request):
        return self._write(request)

    def partial_update(self, request, pk=None):
        return self._write(request, get_object_or_404(self.get_queryset(), pk=pk))


class HazardViewSet(viewsets.GenericViewSet):
    permission_classes = [RegisterPermission]
    pagination_class = None

    def get_queryset(self):
        return (live_hazards(self.request.user.organization_id)
                .select_related('assessment', 'owner', 'updated_by', 'accepted_by', 'controls_verified_by'))

    def list(self, request):
        lookup = matrix(request.user.organization_id)
        qs, p = self.get_queryset(), request.query_params
        if p.get('assessment'):
            qs = qs.filter(assessment_id=p['assessment'])
        if q := p.get('q', '').strip():
            qs = qs.filter(Q(ref__icontains=q) | Q(previous_ref__icontains=q) | Q(source_ref__icontains=q) | Q(activity__icontains=q)
                           | Q(hazard__icontains=q) | Q(hazardous_event__icontains=q) | Q(consequences__icontains=q))
        if p.get('unscored') == '1':
            qs = qs.filter(Q(initial_probability__isnull=True) | Q(residual_probability__isnull=True))
        if p.get('acceptance') == 'missing':
            qs = qs.filter(residual_probability__isnull=False, acceptance='')
        if p.get('incomplete') == '1':
            qs = qs.filter(incomplete_q())
        if p.get('due') == '1':
            qs = qs.filter(review_due__lte=timezone.localdate() + timedelta(days=REVIEW_DUE_SOON_DAYS))
        if p.get('unverified') == '1':
            qs = qs.filter(residual_probability__isnull=False, controls_verified_on__isnull=True)
        rows = list(qs)
        # Matrix filters: a band, or one cell (?cell=4-5) of the initial or residual rating.
        which = 'initial' if p.get('which') == 'initial' else 'residual'
        if band := p.get('band'):
            rows = [h for h in rows if (pe := _pair(h, which))[0] and lookup[pe].code == band]
        if cell := p.get('cell'):
            want = tuple(int(x) for x in cell.split('-'))
            rows = [h for h in rows if _pair(h, which) == want]
        return Response([hazard_data(h, lookup) for h in rows])

    def retrieve(self, request, pk=None):
        from apps.corrective_actions.models import CorrectiveAction
        h = get_object_or_404(self.get_queryset(), pk=pk)
        events = ContextEvent.objects.filter(entry_id=h.pk).select_related('actor', 'import_batch')
        actions = CorrectiveAction.objects.filter(source_risk_assessment=h, is_deleted=False)
        return Response({**hazard_data(h, matrix(request.user.organization_id)),
                         'history': [event_data(e) for e in events],
                         'actions': [{'id': str(a.id), 'reference_number': a.reference_number, 'title': a.title,
                                      'status': a.status, 'status_display': a.get_status_display(),
                                      'target_date': a.target_date} for a in actions]})

    def _write(self, request, hazard=None):
        s = HazardWriteSerializer(data=request.data, partial=hazard is not None, context={'request': request})
        s.is_valid(raise_exception=True)
        saved, error = service_call(lambda: save_hazard(organization_id=request.user.organization_id,
                                                        data=dict(s.validated_data), by=request.user, hazard=hazard))
        if error:
            return error
        fresh = self.get_queryset().get(pk=saved.pk)
        return Response(hazard_data(fresh, matrix(request.user.organization_id)),
                        status=status.HTTP_201_CREATED if hazard is None else 200)

    def create(self, request):
        return self._write(request)

    def partial_update(self, request, pk=None):
        return self._write(request, get_object_or_404(self.get_queryset(), pk=pk))

    def destroy(self, request, pk=None):
        h = get_object_or_404(self.get_queryset(), pk=pk)
        _, error = service_call(lambda: delete_hazard(h, by=request.user))
        return error or Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'])
    def verify(self, request, pk=None):
        h = get_object_or_404(self.get_queryset(), pk=pk)
        s = VerifySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        _, error = service_call(lambda: verify_controls(hazard=h, by=request.user, **s.validated_data))
        return error or self.retrieve(request, pk)


def _pair(h: Hazard, which: str):
    return (h.initial_probability, h.initial_effect) if which == 'initial' else (h.residual_probability, h.residual_effect)


class ReviewViewSet(viewsets.GenericViewSet):
    """Six-monthly formal HIRA reviews (HSP-612 §10)."""
    permission_classes = [RegisterPermission]
    pagination_class = None

    def get_queryset(self):
        return HiraReview.objects.filter(organization_id=self.request.user.organization_id).select_related('recorded_by')

    def list(self, request):
        return Response([review_data(r) for r in self.get_queryset()])

    def create(self, request):
        s = ReviewSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        review, error = service_call(lambda: save_review(organization_id=request.user.organization_id,
                                                         data=dict(s.validated_data), by=request.user))
        return error or Response(review_data(review), status=status.HTTP_201_CREATED)


class ValidationViewSet(viewsets.GenericViewSet):
    """VALIDATION ACTIONS: what must be checked before the HIRA is relied on. HSE edits; readers see them."""
    permission_classes = [RegisterPermission]
    pagination_class = None

    def get_queryset(self):
        return ValidationAction.objects.filter(organization_id=self.request.user.organization_id).select_related('updated_by')

    def list(self, request):
        return Response([validation_data(v) for v in self.get_queryset()])

    def _write(self, request, item=None):
        s = ValidationWriteSerializer(data=request.data, partial=item is not None)
        s.is_valid(raise_exception=True)
        saved, error = service_call(lambda: save_validation(organization_id=request.user.organization_id,
                                                            data=dict(s.validated_data), by=request.user, action=item))
        return error or Response(validation_data(saved), status=status.HTTP_200_OK if item else status.HTTP_201_CREATED)

    def create(self, request):
        return self._write(request)

    def partial_update(self, request, pk=None):
        return self._write(request, get_object_or_404(self.get_queryset(), pk=pk))


class SummaryView(APIView):
    """Attention counts and the matrix heat map: hazards per cell, initial and residual."""
    permission_classes = [requires(read=Capability.REGISTERS_VIEW)]

    def get(self, request):
        org_id = request.user.organization_id
        heat = {'initial': {}, 'residual': {}}
        qs = live_hazards(org_id)
        if request.query_params.get('assessment'):
            qs = qs.filter(assessment_id=request.query_params['assessment'])
        for h in qs.only('initial_probability', 'initial_effect', 'residual_probability', 'residual_effect'):
            for which in ('initial', 'residual'):
                p, e = _pair(h, which)
                key = f'{p}-{e}' if p and e else 'unscored'
                heat[which][key] = heat[which].get(key, 0) + 1
        latest = HiraReview.objects.filter(organization_id=org_id).select_related('recorded_by').first()
        from apps.context.control import controls
        return Response({'attention': attention(org_id), 'heat': heat,
                         'last_review': review_data(latest) if latest else None, 'control': controls(org_id)['hira']})
