from datetime import timedelta
from functools import reduce
from operator import and_

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.context.models import ContextEvent
from apps.context.serializers import event_data
from apps.context.views import RegisterPermission, service_call
from apps.core.permissions import requires
from . import ai
from .constants import (
    GAP_STATUSES, REVIEW_DUE_SOON_DAYS, Applicability, ComplianceStatus, Kind, Priority, ReviewKind,
)
from .models import AiRequest, Decision, LegalReview, LegalSource, Renewal, Requirement
from .serializers import (
    DecisionWriteSerializer, EvaluationSerializer, RenewalWriteSerializer, RequirementWriteSerializer,
    ReviewSerializer, SourceWriteSerializer, decision_data, evaluation_data, renewal_data, requirement_data,
    review_data, source_data,
)
from .services import (
    attention, delete_record, delete_requirement, delete_source, incomplete_q, live, record_evaluation, renewal_status,
    save_decision, save_renewal, save_requirement, save_review, save_source,
)

SEARCH_FIELDS = ('ref', 'theme', 'clause', 'requirement', 'trigger', 'sites', 'accountable', 'supporting',
                 'applicability_reason', 'required_evidence', 'regulator', 'caution', 'party', 'source_type',
                 'document_version', 'source__code', 'source__title', 'source__citation', 'source__topic')


def word_search(qs, text: str, fields):
    """Every word must appear in some field: 'fire kumasi' finds fire duties at Kumasi."""
    words = [w for w in text.split() if w]
    if not words:
        return qs
    return qs.filter(reduce(and_, [reduce(lambda a, f: a | Q(**{f'{f}__icontains': w}), fields, Q())
                                   for w in words]))


class _Crud(viewsets.GenericViewSet):
    """List, create, update, soft-delete one table; subclasses name the model, shape and service."""
    permission_classes = [RegisterPermission]
    pagination_class = None
    model = writer = None
    related: tuple = ()

    def get_queryset(self):
        return live(self.model, self.request.user.organization_id).select_related(*self.related)

    def shape(self, obj):
        raise NotImplementedError

    def save(self, request, data, obj):
        raise NotImplementedError

    def remove(self, obj, by):
        delete_record(obj, by=by)

    def list(self, request):
        return Response([self.shape(o) for o in self.get_queryset()])

    def retrieve(self, request, pk=None):
        return Response(self.shape(get_object_or_404(self.get_queryset(), pk=pk)))

    def _write(self, request, obj=None):
        s = self.writer(data=request.data, partial=obj is not None, context={'request': request})
        s.is_valid(raise_exception=True)
        saved, error = service_call(lambda: self.save(request, dict(s.validated_data), obj))
        if error:
            return error
        return Response(self.shape(self.get_queryset().get(pk=saved.pk)),
                        status=status.HTTP_201_CREATED if obj is None else 200)

    def create(self, request):
        return self._write(request)

    def partial_update(self, request, pk=None):
        return self._write(request, get_object_or_404(self.get_queryset(), pk=pk))

    def destroy(self, request, pk=None):
        obj = get_object_or_404(self.get_queryset(), pk=pk)
        _, error = service_call(lambda: self.remove(obj, request.user))
        return error or Response(status=status.HTTP_204_NO_CONTENT)


class SourceViewSet(_Crud):
    model, writer, related = LegalSource, SourceWriteSerializer, ('superseded_by',)

    def list(self, request):
        qs = self.get_queryset().annotate(n=Count('requirements', filter=Q(requirements__is_deleted=False)))
        if q := request.query_params.get('q', '').strip():
            qs = word_search(qs, q, ('code', 'title', 'citation', 'topic', 'status', 'note', 'legacy_location'))
        return Response([source_data(s, s.n) for s in qs.order_by('position', 'code')])

    def shape(self, s):
        return source_data(s, live(Requirement, s.organization_id).filter(source=s).count())

    def save(self, request, data, obj):
        return save_source(organization_id=request.user.organization_id, data=data, by=request.user, source=obj)

    def remove(self, obj, by):
        delete_source(obj, by=by)


class RequirementViewSet(_Crud):
    model, writer, related = Requirement, RequirementWriteSerializer, ('source', 'owner', 'updated_by')

    def list(self, request):
        qs, p = self.get_queryset(), request.query_params
        soon = timezone.localdate() + timedelta(days=REVIEW_DUE_SOON_DAYS)
        if p.get('kind') in Kind.values:
            qs = qs.filter(kind=p['kind'])
        for param in ('applicability', 'status', 'priority'):
            if values := p.getlist(param):
                qs = qs.filter(**{f'{param}__in': values})
        if p.get('source'):
            qs = qs.filter(source__code__iexact=p['source']) if not _uuid(p['source']) else qs.filter(source_id=p['source'])
        if p.get('accountable'):
            qs = qs.filter(Q(accountable__icontains=p['accountable']) | Q(supporting__icontains=p['accountable']))
        if p.get('gap') == '1':
            qs = qs.filter(status__in=GAP_STATUSES)
        if p.get('due') == '1':
            qs = qs.exclude(applicability=Applicability.NOT_APPLICABLE).filter(review_due__lte=soon)
        if p.get('incomplete') == '1':
            qs = qs.filter(incomplete_q())
        if p.get('refs'):
            qs = qs.filter(ref__in=[r.strip().upper() for r in p['refs'].split(',')])
        if q := p.get('q', '').strip():
            qs = word_search(qs, q, SEARCH_FIELDS)
        return Response([requirement_data(r) for r in qs.order_by('kind', 'position', 'ref')])

    def retrieve(self, request, pk=None):
        from apps.corrective_actions.models import CorrectiveAction
        r = get_object_or_404(self.get_queryset(), pk=pk)
        events = ContextEvent.objects.filter(entry_id=r.pk).select_related('actor', 'import_batch')
        actions = CorrectiveAction.objects.filter(source_legal_review=r, is_deleted=False)
        return Response({
            **requirement_data(r),
            'source_detail': source_data(r.source) if r.source else None,
            'evaluations': [evaluation_data(e) for e in r.evaluations.select_related('evaluator')],
            'renewals': [renewal_data(x) for x in live(Renewal, r.organization_id).filter(requirement=r)
                         .select_related('requirement')],
            'decisions': [decision_data(d) for d in r.decisions.filter(is_deleted=False)],
            'history': [event_data(e) for e in events],
            'actions': [{'id': str(a.id), 'reference_number': a.reference_number, 'title': a.title,
                         'status': a.status, 'status_display': a.get_status_display(),
                         'target_date': a.target_date, 'source_reference': a.source_reference} for a in actions],
        })

    def shape(self, r):
        return requirement_data(r)

    def save(self, request, data, obj):
        return save_requirement(organization_id=request.user.organization_id, data=data, by=request.user,
                                requirement=obj)

    def remove(self, obj, by):
        delete_requirement(obj, by=by)

    @action(detail=True, methods=['post'])
    def evaluate(self, request, pk=None):
        r = get_object_or_404(self.get_queryset(), pk=pk)
        s = EvaluationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        _, error = service_call(lambda: record_evaluation(requirement=r, data=dict(s.validated_data), by=request.user))
        return error or self.retrieve(request, pk)


def _uuid(text: str) -> bool:
    return len(text) == 36 and text.count('-') == 4


class RenewalViewSet(_Crud):
    model, writer, related = Renewal, RenewalWriteSerializer, ('requirement',)

    def list(self, request):
        rows = [renewal_data(r) for r in self.get_queryset()]
        if alert := request.query_params.get('alert'):
            wanted = {'due': {'due_30', 'due_60'}}.get(alert, {alert})
            rows = [r for r in rows if r['alert'] in wanted]
        return Response(rows)

    def shape(self, r):
        return renewal_data(r)

    def save(self, request, data, obj):
        return save_renewal(organization_id=request.user.organization_id, data=data, by=request.user, renewal=obj)


class DecisionViewSet(_Crud):
    model, writer = Decision, DecisionWriteSerializer

    def get_queryset(self):
        return super().get_queryset().prefetch_related('requirements')

    def shape(self, d):
        return decision_data(d)

    def save(self, request, data, obj):
        return save_decision(organization_id=request.user.organization_id, data=data, by=request.user, decision=obj)


class ReviewViewSet(viewsets.GenericViewSet):
    """Quarterly change/action checks and six-monthly evaluation rounds (HSP-613)."""
    permission_classes = [RegisterPermission]
    pagination_class = None

    def get_queryset(self):
        return LegalReview.objects.filter(organization_id=self.request.user.organization_id).select_related('recorded_by')

    def list(self, request):
        return Response([review_data(r) for r in self.get_queryset()])

    def create(self, request):
        s = ReviewSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        review, error = service_call(lambda: save_review(organization_id=request.user.organization_id,
                                                         data=dict(s.validated_data), by=request.user))
        return error or Response(review_data(review), status=status.HTTP_201_CREATED)


class SummaryView(APIView):
    """Attention counts and breakdowns for the register header."""
    permission_classes = [requires(read=Capability.REGISTERS_VIEW)]

    def get(self, request):
        org_id = request.user.organization_id
        reqs = live(Requirement, org_id)
        by = lambda field, choices: {v: reqs.filter(**{field: v}).count() for v, _ in choices}  # noqa: E731
        renewals = [renewal_status(r)[0] for r in live(Renewal, org_id)]
        return Response({
            'attention': attention(org_id),
            'by_status': by('status', ComplianceStatus.choices),
            'by_applicability': by('applicability', Applicability.choices),
            'by_priority': by('priority', Priority.choices),
            'renewals': {code: renewals.count(code) for code in
                         ('expired', 'due_30', 'due_60', 'current', 'date_missing', 'not_assessed')},
            'last_reviews': {k: (review_data(r) if (r := LegalReview.objects.filter(organization_id=org_id, kind=k)
                                                    .select_related('recorded_by').first()) else None)
                             for k in ReviewKind.values},
            'ai_enabled': ai.enabled(),
        })


class AiRequestSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=['ask', 'update'])
    prompt = serializers.CharField(allow_blank=True, trim_whitespace=False)
    source_note = serializers.CharField(allow_blank=True, required=False, default='')


class AcceptSerializer(serializers.Serializer):
    index = serializers.IntegerField(min_value=0)
    edits = serializers.DictField(child=serializers.CharField(allow_blank=True), required=False)


def ai_data(r: AiRequest) -> dict:
    return {'id': str(r.id), 'kind': r.kind, 'prompt': r.prompt, 'source_note': r.source_note, 'status': r.status,
            'error': r.error, 'result': r.result, 'applied': r.applied, 'model': r.model,
            'asked_by': r.asked_by.full_name, 'created_at': r.created_at}


class AiViewSet(viewsets.GenericViewSet):
    """Ask the register a question (readers) or propose updates from a change (HSE). Answers arrive by polling."""
    # Asking is reading; proposing and accepting updates are checked for ohs.manage in ai.py.
    permission_classes = [requires(read=Capability.REGISTERS_VIEW, write=Capability.REGISTERS_VIEW)]
    pagination_class = None

    def get_queryset(self):
        qs = AiRequest.objects.filter(organization_id=self.request.user.organization_id).select_related('asked_by')
        # Questions are private to who asked; proposed updates are shared by the HSE team.
        return qs.filter(Q(kind='update') | Q(asked_by=self.request.user)) \
            if self.request.user.has_capability(Capability.OHS_MANAGE) else qs.filter(asked_by=self.request.user)

    def list(self, request):
        qs = self.get_queryset()
        if request.query_params.get('kind') in ('ask', 'update'):
            qs = qs.filter(kind=request.query_params['kind'])
        return Response([ai_data(r) for r in qs[:20]])

    def retrieve(self, request, pk=None):
        return Response(ai_data(get_object_or_404(self.get_queryset(), pk=pk)))

    def create(self, request):
        s = AiRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        req, error = service_call(lambda: ai.start(organization_id=request.user.organization_id, by=request.user,
                                                   **s.validated_data))
        if error:
            if error.status_code == 400 and not ai.enabled():
                error.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return error
        return Response(ai_data(AiRequest.objects.select_related('asked_by').get(pk=req.pk)),
                        status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        req = get_object_or_404(self.get_queryset(), pk=pk)
        s = AcceptSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        ref, error = service_call(lambda: ai.accept(req, s.validated_data['index'], by=request.user,
                                                    edits=s.validated_data.get('edits')))
        if error:
            return error
        req.refresh_from_db()
        return Response({**ai_data(req), 'saved_ref': ref})
