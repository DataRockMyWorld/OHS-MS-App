from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.context.models import ContextEvent
from apps.context.serializers import event_data
from apps.context.views import RegisterPermission, service_call
from .constants import PERIODS
from .models import Indicator, Objective, ObjectiveYear, ProgrammeStep
from .serializers import (
    ApproveSerializer, IndicatorWriteSerializer, MeasurementWriteSerializer, ObjectiveWriteSerializer, ScoreSerializer,
    StepWriteSerializer, YearCreateSerializer, YearWriteSerializer, objective_data, uses_tracker, year_data,
)
from .services import (
    approve_year, close_year, create_year, delete_objective, delete_part, live, period_range, pi_figure, record_measurement,
    record_score, save_indicator, save_objective, save_step, update_year,
)


def _reason(request) -> str:
    return str(request.data.get('reason') or request.query_params.get('reason') or '')


def _valid(serializer):
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def objectives(organization_id):
    """Objectives with everything their rows show, in a fixed number of queries."""
    return (live(Objective, organization_id)
            .select_related('year', 'owner', 'updated_by', 'successor__year', 'risk_or_opportunity')
            .prefetch_related(
                'scores__scored_by',
                Prefetch('indicators', Indicator.objects.filter(is_deleted=False)
                         .prefetch_related('measurements__recorded_by'), to_attr='live_indicators'),
                Prefetch('steps', ProgrammeStep.objects.filter(is_deleted=False), to_attr='live_steps')))


def detail(objective_id, organization_id) -> dict:
    from apps.corrective_actions.models import CorrectiveAction
    o = get_object_or_404(objectives(organization_id), pk=objective_id)
    data = objective_data(o)
    # The tracker moves on after a figure is confirmed (late reviews); show where they now differ.
    for shown, indicator in zip(data['indicators'], o.live_indicators):
        if uses_tracker(indicator):
            for m in shown['measurements']:
                now = pi_figure(organization_id, o.year.year, m['period'])
                m['tracker_now'] = float(now['value']) if now else None
    actions = CorrectiveAction.objects.filter(source_objective=o, is_deleted=False)
    return {
        **data,
        'actions': [{'id': str(a.id), 'reference_number': a.reference_number, 'title': a.title, 'status': a.status,
                     'status_display': a.get_status_display(), 'target_date': a.target_date} for a in actions],
        'history': [event_data(e) for e in ContextEvent.objects.filter(entry_id=o.pk)
                    .select_related('actor', 'import_batch')],
    }


class _Base(viewsets.GenericViewSet):
    permission_classes = [RegisterPermission]
    pagination_class = None

    @property
    def org_id(self):
        return self.request.user.organization_id


class YearViewSet(_Base):
    def get_queryset(self):
        return ObjectiveYear.objects.filter(organization_id=self.org_id).select_related('approval_recorded_by', 'closed_by')

    def _one(self, pk, code=200):
        return Response(year_data(self.get_queryset().get(pk=pk), timezone.localdate()), status=code)

    def list(self, request):
        return Response([year_data(y, timezone.localdate()) for y in self.get_queryset()])

    def retrieve(self, request, pk=None):
        y = get_object_or_404(self.get_queryset(), pk=pk)
        history = ContextEvent.objects.filter(entry_id=y.pk).select_related('actor', 'import_batch')
        return Response({**year_data(y, timezone.localdate()), 'history': [event_data(e) for e in history]})

    def create(self, request):
        data = _valid(YearCreateSerializer(data=request.data))
        y, error = service_call(lambda: create_year(organization_id=self.org_id, by=request.user, **data))
        return error or self._one(y.pk, status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        y = get_object_or_404(self.get_queryset(), pk=pk)
        data = _valid(YearWriteSerializer(y, data=request.data, partial=True, context={'request': request}))
        _, error = service_call(lambda: update_year(y, data=data, by=request.user))
        return error or self._one(pk)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        y = get_object_or_404(self.get_queryset(), pk=pk)
        data = _valid(ApproveSerializer(data=request.data))
        _, error = service_call(lambda: approve_year(y, by=request.user, **data))
        return error or self._one(pk)

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        y = get_object_or_404(self.get_queryset(), pk=pk)
        _, error = service_call(lambda: close_year(y, note=str(request.data.get('note') or ''), by=request.user))
        return error or self._one(pk)


class ObjectiveViewSet(_Base):
    def list(self, request):
        qs, year = objectives(self.org_id), request.query_params.get('year', '')
        if year.isdigit():
            qs = qs.filter(year__year=int(year))
        return Response([objective_data(o) for o in qs])

    def retrieve(self, request, pk=None):
        return Response(detail(pk, self.org_id))

    def create(self, request):
        data = _valid(ObjectiveWriteSerializer(data=request.data, context={'request': request}))
        year = data.pop('year', None)
        if year is None:
            return Response({'year': ['Choose the year.']}, status=status.HTTP_400_BAD_REQUEST)
        o, error = service_call(lambda: save_objective(year=year, data=data, by=request.user, reason=_reason(request)))
        return error or Response(detail(o.pk, self.org_id), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        o = get_object_or_404(objectives(self.org_id), pk=pk)
        data = _valid(ObjectiveWriteSerializer(o, data=request.data, partial=True, context={'request': request}))
        if data.pop('year', o.year) != o.year:
            return Response({'year': ['An objective stays in its year.']}, status=status.HTTP_400_BAD_REQUEST)
        _, error = service_call(lambda: save_objective(year=o.year, objective=o, data=data, by=request.user,
                                                       reason=_reason(request)))
        return error or Response(detail(pk, self.org_id))

    def destroy(self, request, pk=None):
        o = get_object_or_404(objectives(self.org_id), pk=pk)
        _, error = service_call(lambda: delete_objective(o, by=request.user, reason=_reason(request)))
        return error or Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'])
    def score(self, request, pk=None):
        o = get_object_or_404(objectives(self.org_id), pk=pk)
        data = _valid(ScoreSerializer(data=request.data))
        _, error = service_call(lambda: record_score(objective=o, by=request.user, **data))
        return error or Response(detail(pk, self.org_id))

    def _add(self, request, pk, serializer, save):
        o = get_object_or_404(objectives(self.org_id), pk=pk)
        data = _valid(serializer(data=request.data, context={'request': request}))
        _, error = service_call(lambda: save(objective=o, data=data, by=request.user, reason=_reason(request)))
        return error or Response(detail(pk, self.org_id), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def indicators(self, request, pk=None):
        return self._add(request, pk, IndicatorWriteSerializer, save_indicator)

    @action(detail=True, methods=['post'])
    def steps(self, request, pk=None):
        return self._add(request, pk, StepWriteSerializer, save_step)


class _PartViewSet(_Base):
    """Change or remove one indicator or step; answers with the whole objective."""
    model = writer = None

    def get_queryset(self):
        return live(self.model, self.org_id).filter(objective__is_deleted=False).select_related('objective__year')

    def save(self, part, data, request):
        raise NotImplementedError

    def partial_update(self, request, pk=None):
        part = get_object_or_404(self.get_queryset(), pk=pk)
        data = _valid(self.writer(part, data=request.data, partial=True, context={'request': request}))
        _, error = service_call(lambda: self.save(part, data, request))
        return error or Response(detail(part.objective_id, self.org_id))

    def destroy(self, request, pk=None):
        part = get_object_or_404(self.get_queryset(), pk=pk)
        _, error = service_call(lambda: delete_part(part, by=request.user, reason=_reason(request)))
        return error or Response(detail(part.objective_id, self.org_id))


class IndicatorViewSet(_PartViewSet):
    model, writer = Indicator, IndicatorWriteSerializer

    def save(self, part, data, request):
        return save_indicator(objective=part.objective, indicator=part, data=data, by=request.user, reason=_reason(request))

    @action(detail=True, methods=['post'])
    def measure(self, request, pk=None):
        part = get_object_or_404(self.get_queryset(), pk=pk)
        data = _valid(MeasurementWriteSerializer(data=request.data))
        _, error = service_call(lambda: record_measurement(indicator=part, by=request.user, **data))
        return error or Response(detail(part.objective_id, self.org_id))

    @action(detail=True, methods=['get'])
    def suggestion(self, request, pk=None):
        """The PI tracker's figure for a period, for HSE to confirm."""
        part, period = get_object_or_404(self.get_queryset(), pk=pk), request.query_params.get('period')
        year = part.objective.year.year
        if not uses_tracker(part) or period not in PERIODS or period_range(year, period)[0] > timezone.localdate():
            return Response({'figure': None})
        figure = pi_figure(self.org_id, year, period)
        return Response({'figure': {**figure, 'value': float(figure['value'])} if figure else None})


class StepViewSet(_PartViewSet):
    model, writer = ProgrammeStep, StepWriteSerializer

    def save(self, part, data, request):
        return save_step(objective=part.objective, step=part, data=data, by=request.user, reason=_reason(request))
