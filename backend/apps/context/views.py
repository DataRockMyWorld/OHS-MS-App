from datetime import timedelta

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.core.permissions import HasCapability, requires
from . import control as document_control, exporter, importer
from .constants import REVIEW_DUE_SOON_DAYS, ControlStatus, EntryStatus, Register
from .models import (
    ContextEvent, ContextIssue, ContextReview, ImportBatch, InterestedParty, ManagementSystemScope, RiskOrOpportunity,
)
from .serializers import (
    IssueWriteSerializer, MatrixCellSerializer, PartyWriteSerializer, QuarterSerializer, ResidualSerializer,
    ReviewSerializer, RiskWriteSerializer, ScopeSerializer, batch_data, event_data, issue_data, party_data,
    review_data, risk_data,
)
from .services import (
    ContextPermissionError, ContextServiceError, RegisterService, attention, bands, incomplete_q, last_completed_quarter,
    live, matrix, quarter_end, record_quarter, record_residual, save_matrix, save_review, save_scope,
)

RegisterPermission = requires(read=Capability.REGISTERS_VIEW, write=Capability.OHS_MANAGE)


def service_call(fn):
    try:
        return fn(), None
    except ContextPermissionError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except ContextServiceError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class RegisterViewSet(viewsets.GenericViewSet):
    """List, read, create, update and (soft) delete one register. Subclasses name the model and shape."""
    permission_classes = [RegisterPermission]
    pagination_class = None
    model = None
    write_serializer = None
    search_fields: tuple = ()

    def get_queryset(self):
        return (live(self.model, self.request.user.organization_id)
                .select_related('owner', 'updated_by', *self.related)
                .prefetch_related(*self.prefetch))

    related: tuple = ()
    prefetch: tuple = ()

    def shape(self, entry):
        raise NotImplementedError

    def filter_rows(self, qs, params):
        return qs

    def list(self, request):
        qs, params = self.get_queryset(), request.query_params
        if q := params.get('q', '').strip():
            cond = Q(ref__icontains=q)
            for f in self.search_fields:
                cond |= Q(**{f'{f}__icontains': q})
            qs = qs.filter(cond)
        if params.get('incomplete') == '1':
            qs = qs.filter(incomplete_q(self.model))
        if params.get('due') == '1':
            qs = qs.filter(review_due__lte=timezone.localdate() + timedelta(days=REVIEW_DUE_SOON_DAYS))
        if params.get('scope'):
            qs = qs.filter(scope=params['scope']) if hasattr(self.model, 'scope') else qs
        return Response([self.shape(e) for e in self.filter_rows(qs, params)])

    def retrieve(self, request, pk=None):
        entry = get_object_or_404(self.get_queryset(), pk=pk)
        events = ContextEvent.objects.filter(entry_id=entry.pk).select_related('actor', 'import_batch')
        return Response({**self.shape(entry), **self.extra(entry),
                         'history': [event_data(e) for e in events]})

    def extra(self, entry) -> dict:
        return {}

    def _write(self, request, entry=None):
        serializer = self.write_serializer(data=request.data, partial=entry is not None, context={'request': request})
        serializer.is_valid(raise_exception=True)
        saved, error = service_call(lambda: RegisterService.save(
            self.model, organization_id=request.user.organization_id, data=dict(serializer.validated_data),
            by=request.user, entry=entry,
        ))
        if error:
            return error
        fresh = self.get_queryset().get(pk=saved.pk)
        return Response(self.shape(fresh), status=status.HTTP_201_CREATED if entry is None else status.HTTP_200_OK)

    def create(self, request):
        return self._write(request)

    def partial_update(self, request, pk=None):
        return self._write(request, get_object_or_404(self.get_queryset(), pk=pk))

    def destroy(self, request, pk=None):
        entry = get_object_or_404(self.get_queryset(), pk=pk)
        _, error = service_call(lambda: RegisterService.delete(entry, by=request.user))
        return error or Response(status=status.HTTP_204_NO_CONTENT)


class IssueViewSet(RegisterViewSet):
    model = ContextIssue
    write_serializer = IssueWriteSerializer
    related = ('lead_department',)
    prefetch = ('supporting_departments',)
    search_fields = ('description', 'effect_on_ohsms', 'action')

    def shape(self, entry):
        return issue_data(entry)

    def filter_rows(self, qs, params):
        for f in ('swot', 'status'):
            if params.get(f):
                qs = qs.filter(**{f: params[f]})
        return qs

    def extra(self, entry):
        risk = live(RiskOrOpportunity, entry.organization_id).filter(source_issue=entry).first()
        return {'risk_entry': {'id': str(risk.id), 'ref': risk.ref} if risk else None}


class PartyViewSet(RegisterViewSet):
    model = InterestedParty
    write_serializer = PartyWriteSerializer
    search_fields = ('name', 'needs_expectations', 'legal_requirements')

    def shape(self, entry):
        return party_data(entry)

    def filter_rows(self, qs, params):
        if params.get('priority'):
            qs = qs.filter(priority=params['priority'])
        if params.get('legal') == 'unverified':
            qs = qs.exclude(legal_requirements='').filter(legal_verified=False)
        return qs

    def extra(self, entry):
        risk = live(RiskOrOpportunity, entry.organization_id).filter(source_party=entry).first()
        return {'risk_entry': {'id': str(risk.id), 'ref': risk.ref} if risk else None}


class RiskViewSet(RegisterViewSet):
    model = RiskOrOpportunity
    write_serializer = RiskWriteSerializer
    related = ('lead_department', 'source_issue', 'source_party', 'residual_assessed_by')
    prefetch = ('supporting_departments', 'quarterly_reviews__reviewed_by')
    search_fields = ('risk', 'opportunity', 'risk_actions', 'opportunity_actions')

    def list(self, request):
        self._lookup = matrix(request.user.organization_id)
        return super().list(request)

    def retrieve(self, request, pk=None):
        self._lookup = matrix(request.user.organization_id)
        return super().retrieve(request, pk)

    def _write(self, request, entry=None):
        self._lookup = matrix(request.user.organization_id)
        return super()._write(request, entry)

    def shape(self, entry):
        return risk_data(entry, self._lookup)

    def filter_rows(self, qs, params):
        if params.get('status'):
            qs = qs.filter(status=params['status'])
        source = params.get('source')
        if source == 'internal':
            qs = qs.filter(source_issue__scope='internal')
        elif source == 'external':
            qs = qs.filter(source_issue__scope='external')
        elif source == 'party':
            qs = qs.filter(source_party__isnull=False)
        elif source == 'other':
            qs = qs.filter(source_issue__isnull=True, source_party__isnull=True)
        if params.get('quarter_due') == '1':
            year, quarter = last_completed_quarter(timezone.localdate())
            qs = qs.filter(status=EntryStatus.OPEN, created_at__date__lte=quarter_end(year, quarter)).exclude(
                quarterly_reviews__year=year, quarterly_reviews__quarter=quarter)
        rows = list(qs)
        if band := params.get('band'):
            rows = [r for r in rows if r.probability and r.effect and self._lookup[(r.probability, r.effect)].code == band]
        return rows

    def extra(self, entry):
        from apps.corrective_actions.models import CorrectiveAction
        actions = CorrectiveAction.objects.filter(source_context_risk=entry, is_deleted=False)
        return {'actions': [{'id': str(a.id), 'reference_number': a.reference_number, 'title': a.title,
                             'status': a.status, 'status_display': a.get_status_display(),
                             'target_date': a.target_date} for a in actions]}

    @action(detail=True, methods=['post'])
    def quarter(self, request, pk=None):
        entry = get_object_or_404(self.get_queryset(), pk=pk)
        s = QuarterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        _, error = service_call(lambda: record_quarter(entry=entry, by=request.user, **s.validated_data))
        return error or self.retrieve(request, pk)

    @action(detail=True, methods=['post'])
    def residual(self, request, pk=None):
        entry = get_object_or_404(self.get_queryset(), pk=pk)
        s = ResidualSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        _, error = service_call(lambda: record_residual(entry=entry, by=request.user, **s.validated_data))
        return error or self.retrieve(request, pk)


class MatrixView(APIView):
    permission_classes = [RegisterPermission]

    def get(self, request):
        org_id = request.user.organization_id
        lookup = matrix(org_id)
        return Response({
            'bands': [{'code': b.code, 'label': b.label, 'tone': b.tone, 'guidance': b.guidance} for b in bands(org_id)],
            'cells': [{'probability': p, 'effect': e, 'band': lookup[(p, e)].code} for p in range(1, 6) for e in range(1, 6)],
        })

    def put(self, request):
        s = MatrixCellSerializer(data=request.data.get('cells', []), many=True)
        s.is_valid(raise_exception=True)
        _, error = service_call(lambda: save_matrix(organization_id=request.user.organization_id,
                                                    cells=s.validated_data, by=request.user))
        return error or self.get(request)


class ReviewViewSet(viewsets.GenericViewSet):
    """Annual context reviews (HSP-400 §5, §6.1, §10)."""
    permission_classes = [RegisterPermission]
    pagination_class = None

    def get_queryset(self):
        return ContextReview.objects.filter(organization_id=self.request.user.organization_id).select_related('recorded_by')

    def list(self, request):
        return Response([review_data(r) for r in self.get_queryset()])

    def create(self, request):
        s = ReviewSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        review, error = service_call(lambda: save_review(organization_id=request.user.organization_id,
                                                         data=dict(s.validated_data), by=request.user))
        return error or Response(review_data(review), status=status.HTTP_201_CREATED)


class ScopeView(APIView):
    permission_classes = [RegisterPermission]

    def shape(self, scope):
        if scope is None:
            return None
        return {**ScopeSerializer(scope).data, 'updated_at': scope.updated_at,
                'updated_by': scope.updated_by.full_name if scope.updated_by else None}

    def get(self, request):
        return Response(self.shape(ManagementSystemScope.objects.filter(
            organization_id=request.user.organization_id).first()))

    def put(self, request):
        s = ScopeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        scope, error = service_call(lambda: save_scope(organization_id=request.user.organization_id,
                                                       data=dict(s.validated_data), by=request.user))
        return error or Response(self.shape(scope))


class ControlSerializer(serializers.Serializer):
    document_number = serializers.CharField(max_length=40, required=False)
    revision = serializers.CharField(max_length=10, required=False, allow_blank=True)
    revision_date = serializers.DateField(required=False, allow_null=True)
    revision_reason = serializers.CharField(max_length=500, required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=ControlStatus.choices, required=False)
    prepared_by = serializers.CharField(max_length=120, required=False, allow_blank=True)
    prepared_function = serializers.CharField(max_length=120, required=False, allow_blank=True)
    checked_by = serializers.CharField(max_length=120, required=False, allow_blank=True)
    checked_function = serializers.CharField(max_length=120, required=False, allow_blank=True)
    approved_by_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    approver_function = serializers.CharField(max_length=120, required=False, allow_blank=True)
    approved_on = serializers.DateField(required=False, allow_null=True)
    approval_note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class ControlView(APIView):
    """Document control of one register (cover page): read, and completed or corrected by HSE."""
    permission_classes = [RegisterPermission]

    def check(self, register):
        if register not in document_control.CONTROLLED:
            return Response({'detail': 'Not a context register.'}, status=status.HTTP_404_NOT_FOUND)
        return None

    def get(self, request, register):
        return self.check(register) or Response(document_control.controls(request.user.organization_id)[register])

    def patch(self, request, register):
        if bad := self.check(register):
            return bad
        s = ControlSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        _, error = service_call(lambda: document_control.save_control(
            organization_id=request.user.organization_id, register=register, data=dict(s.validated_data),
            by=request.user, note=str(request.data.get('note') or '')))
        return error or Response(document_control.controls(request.user.organization_id)[register])


class ContextSummaryView(APIView):
    """Counts for the register tabs and the attention strip."""
    permission_classes = [RegisterPermission]

    def get(self, request):
        org_id = request.user.organization_id
        return Response({
            'issues': live(ContextIssue, org_id).count(),
            'parties': live(InterestedParty, org_id).count(),
            'risks': live(RiskOrOpportunity, org_id).count(),
            'open_risks': live(RiskOrOpportunity, org_id).filter(status=EntryStatus.OPEN).count(),
            'attention': attention(org_id),
            'controls': document_control.controls(org_id),
            'last_review': (lambda r: review_data(r) if r else None)(
                ContextReview.objects.filter(organization_id=org_id).select_related('recorded_by').first()),
        })


class ImportViewSet(viewsets.GenericViewSet):
    """Upload a register workbook → preview → apply (or discard). HSE Manager only."""
    permission_classes = [HasCapability.of(Capability.OHS_MANAGE)]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = None

    def get_queryset(self):
        return ImportBatch.objects.filter(organization_id=self.request.user.organization_id).select_related(
            'uploaded_by', 'applied_by')

    def list(self, request):
        return Response([{k: v for k, v in batch_data(b).items() if k not in ('preview', 'result')}
                         for b in self.get_queryset()[:20]])

    def retrieve(self, request, pk=None):
        return Response(batch_data(get_object_or_404(self.get_queryset(), pk=pk)))

    def create(self, request):
        file = request.FILES.get('file')
        if not file:
            return Response({'detail': 'Choose the register workbook (.xlsx).'}, status=status.HTTP_400_BAD_REQUEST)
        create_departments = str(request.data.get('create_departments', 'false')).lower() == 'true'
        year = request.data.get('year')
        batch, error = service_call(lambda: importer.upload(
            organization_id=request.user.organization_id, file=file, by=request.user,
            year=int(year) if year else None, create_departments=create_departments,
        ))
        return error or Response(batch_data(batch), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def preview(self, request, pk=None):
        batch = get_object_or_404(self.get_queryset(), pk=pk)
        flag = request.data.get('create_departments')
        batch, error = service_call(lambda: importer.preview(
            batch, by=request.user, create_departments=None if flag is None else str(flag).lower() == 'true'))
        return error or Response(batch_data(batch))

    @action(detail=True, methods=['post'])
    def apply(self, request, pk=None):
        batch = get_object_or_404(self.get_queryset(), pk=pk)
        batch, error = service_call(lambda: importer.apply(batch, by=request.user))
        return error or Response(batch_data(batch))

    @action(detail=True, methods=['post'])
    def discard(self, request, pk=None):
        batch = get_object_or_404(self.get_queryset(), pk=pk)
        batch, error = service_call(lambda: importer.discard(batch, by=request.user))
        return error or Response(batch_data(batch))


class ExportView(APIView):
    """The register as a GPS workbook; ?blank=1 for an empty template."""
    permission_classes = [requires(read=Capability.REGISTERS_VIEW)]

    def get(self, request, register):
        if register not in Register.values:
            return Response({'detail': 'Unknown register.'}, status=status.HTTP_404_NOT_FOUND)
        year = request.query_params.get('year')
        if register == Register.OBJECTIVES:
            from apps.objectives import exporter as objectives_exporter
            result, error = service_call(lambda: objectives_exporter.export(
                organization=request.user.organization, by=request.user,
                year=int(year) if year and year.isdigit() else None, blank=request.query_params.get('blank') == '1'))
            if error:
                return error
            content, name = result
            response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            response['Content-Disposition'] = f'attachment; filename="{name}"'
            return response
        if register in (Register.HIRA, Register.LEGAL):
            if register == Register.HIRA:
                from apps.risk_assessments import exporter as own_exporter
            else:
                from apps.legal import exporter as own_exporter
            content, name = own_exporter.export(organization=request.user.organization, by=request.user,
                                                blank=request.query_params.get('blank') == '1')
            response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            response['Content-Disposition'] = f'attachment; filename="{name}"'
            return response
        content, name = exporter.export(register=register, organization=request.user.organization, by=request.user,
                                        year=int(year) if year and year.isdigit() else None,
                                        blank=request.query_params.get('blank') == '1')
        response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="{name}"'
        return response
