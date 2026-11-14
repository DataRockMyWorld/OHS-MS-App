from datetime import timedelta

from django.http import FileResponse, HttpResponse
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.capabilities import Capability
from apps.core.permissions import requires
from apps.observations.services import month_start
from .constants import PdfStatus, ReportStatus
from .models import InputDefinition, MonthlyReport, ReportSnapshot
from .pdf import render
from .services import (
    InputService, ReportPermissionError, ReportService, ReportServiceError, baselines, changes_since_approval,
    compute, draft_summary, parse_month, readiness,
)


def service_call(fn):
    try:
        return fn(), None
    except ReportPermissionError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except ReportServiceError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def not_found(message='Not found.'):
    return Response({'detail': message}, status=status.HTTP_404_NOT_FOUND)


class InputDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = InputDefinition
        fields = ['id', 'code', 'label', 'unit', 'help_text', 'order', 'is_active']
        read_only_fields = ['id']


class InputEntrySerializer(serializers.Serializer):
    definition = serializers.UUIDField()
    value = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    not_applicable = serializers.BooleanField(default=False)
    na_reason = serializers.CharField(required=False, allow_blank=True, default='')


class NarrativeSerializer(serializers.Serializer):
    executive_summary = serializers.CharField(required=False, allow_blank=True)
    activities = serializers.CharField(required=False, allow_blank=True)
    resource_needs = serializers.CharField(required=False, allow_blank=True)
    next_month = serializers.CharField(required=False, allow_blank=True)


def snapshot_summary(snap: ReportSnapshot) -> dict:
    return {
        'id': str(snap.id), 'revision_number': snap.revision_number, 'approved_by': snap.approved_by.full_name,
        'approved_at': snap.approved_at, 'correction_reason': snap.correction_reason,
        'pdf_status': snap.pdf_status, 'pdf_sha256': snap.pdf_sha256,
    }


class InputDefinitionViewSet(viewsets.GenericViewSet):
    """The organization's monthly inputs. Report viewers read; the HSE Manager maintains."""
    permission_classes = [requires(read=Capability.REPORTS_VIEW, write=Capability.OHS_MANAGE)]
    serializer_class = InputDefinitionSerializer

    def get_queryset(self):
        return InputService.definitions(self.request.user.organization_id, include_retired=True)

    def list(self, request):
        return Response(InputDefinitionSerializer(self.get_queryset(), many=True).data)

    def create(self, request):
        serializer = InputDefinitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: InputService.save_definition(
            organization_id=request.user.organization_id, data=dict(serializer.validated_data), by=request.user,
        ))
        return error or Response(InputDefinitionSerializer(result).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        definition = self.get_object()
        serializer = InputDefinitionSerializer(definition, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: InputService.save_definition(
            organization_id=request.user.organization_id, data=dict(serializer.validated_data), by=request.user,
            definition=definition,
        ))
        return error or Response(InputDefinitionSerializer(result).data)


class MonthlyReportViewSet(viewsets.GenericViewSet):
    """
    /monthly-reports/                list of months
    /monthly-reports/YYYY-MM/        the month: live draft (HSE) or the approved snapshot (report viewers)
    """
    permission_classes = [requires(read=Capability.REPORTS_VIEW, write=Capability.OHS_MANAGE)]
    lookup_field = 'month'
    lookup_value_regex = r'\d{4}-\d{2}'

    def get_queryset(self):
        return MonthlyReport.objects.filter(organization_id=self.request.user.organization_id)

    def _manager(self):
        return self.request.user.has_capability(Capability.OHS_MANAGE)

    def _month(self):
        try:
            return parse_month(self.kwargs['month'])
        except ReportServiceError:
            return None

    def _report(self):
        month = self._month()
        return self.get_queryset().filter(month=month).first() if month else None

    def list(self, request):
        """The last 12 months (for HSE) plus any month with a report, newest first."""
        reports = {
            r.month: r for r in self.get_queryset().prefetch_related('snapshots__approved_by')
        }
        months = set(reports)
        if self._manager():
            current = month_start(timezone.localdate())
            m = current
            for _ in range(12):
                months.add(m)
                m = month_start(m - timedelta(days=1))
        rows = []
        for month in sorted(months, reverse=True):
            report = reports.get(month)
            snaps = list(report.snapshots.all()) if report else []
            if not self._manager() and not snaps:
                continue
            rows.append({
                'month': month.strftime('%Y-%m'),
                'status': report.status if report else None,
                'revision_number': report.revision_number if report else None,
                'latest_approved': snapshot_summary(snaps[0]) if snaps else None,
            })
        return Response(rows)

    def create(self, request):
        result, error = service_call(lambda: ReportService.start(
            organization_id=request.user.organization_id, month=parse_month(str(request.data.get('month', ''))),
            by=request.user,
        ))
        return error or Response({'month': result.month.strftime('%Y-%m')}, status=status.HTTP_201_CREATED)

    def retrieve(self, request, month=None):
        first = self._month()
        if first is None:
            return not_found()
        report = self._report()
        snaps = list(report.snapshots.select_related('approved_by')) if report else []
        org_id = request.user.organization_id
        body = {
            'month': first.strftime('%Y-%m'),
            'snapshots': [snapshot_summary(s) for s in snaps],
            'approved': snaps[0].data if snaps else None,
        }
        if not self._manager():
            if not snaps:
                return not_found('This month’s report has not been approved yet.')
            return Response(body)
        live = compute(org_id, first)
        body.update({
            'report': None if report is None else {
                'status': report.status, 'revision_number': report.revision_number,
                'executive_summary': report.executive_summary, 'activities': report.activities,
                'resource_needs': report.resource_needs, 'next_month': report.next_month,
                'correction_reason': report.correction_reason, 'updated_at': report.updated_at,
                'history': [
                    {'event': h.get_event_display(), 'actor': h.actor.full_name if h.actor else 'System',
                     'comment': h.comment, 'created_at': h.created_at}
                    for h in report.history.select_related('actor')[:50]
                ],
            },
            'live': live,
            'readiness': readiness(org_id, first, report, live['inputs']),
            'baselines': baselines(org_id, first),
            'changes_since_approval': (
                changes_since_approval(snaps[0], live)
                if snaps and report.status == ReportStatus.APPROVED else []
            ),
        })
        return Response(body)

    def partial_update(self, request, month=None):
        report = self._report()
        if report is None:
            return not_found('Start the report first.')
        serializer = NarrativeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: ReportService.update_narrative(
            report=report, data=serializer.validated_data, by=request.user,
        ))
        return error or Response({'updated_at': result.updated_at})

    @action(detail=True, methods=['post'])
    def inputs(self, request, month=None):
        first = self._month()
        serializer = InputEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        definition = InputService.definitions(request.user.organization_id, include_retired=True).filter(
            pk=data['definition'],
        ).first()
        if first is None or definition is None:
            return not_found()
        result, error = service_call(lambda: InputService.record(
            organization_id=request.user.organization_id, definition=definition, month=first,
            value=data.get('value'), not_applicable=data['not_applicable'], na_reason=data['na_reason'],
            by=request.user,
        ))
        return error or Response(InputService.for_month(request.user.organization_id, first))

    @action(detail=True, methods=['get'], url_path='draft-summary')
    def draft_summary(self, request, month=None):
        if not self._manager():
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        first = self._month()
        return Response({'text': draft_summary(compute(request.user.organization_id, first))})

    @action(detail=True, methods=['post'])
    def approve(self, request, month=None):
        report = self._report()
        if report is None:
            return not_found('Start the report first.')
        result, error = service_call(lambda: ReportService.approve(report=report, by=request.user))
        return error or Response(snapshot_summary(result), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def correct(self, request, month=None):
        report = self._report()
        if report is None:
            return not_found()
        result, error = service_call(lambda: ReportService.start_correction(
            report=report, reason=str(request.data.get('reason', '')), by=request.user,
        ))
        return error or Response({'revision_number': result.revision_number})

    @action(detail=True, methods=['get'], url_path='preview-pdf')
    def preview_pdf(self, request, month=None):
        """The draft as a PDF, from live figures, marked DRAFT."""
        report = self._report()
        if not self._manager():
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        first = self._month()
        org_id = request.user.organization_id
        live = compute(org_id, first)
        data = {
            **live, 'organization': request.user.organization.name,
            'narrative': {f: getattr(report, f, '') for f in
                          ('executive_summary', 'activities', 'resource_needs', 'next_month')},
            'baselines': baselines(org_id, first), 'revision': report.revision_number if report else 1,
        }
        response = HttpResponse(render(data, draft=True), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="OHS-report-{first:%Y-%m}-draft.pdf"'
        response['Cache-Control'] = 'private, no-store'
        return response

    @action(detail=True, methods=['get'], url_path=r'snapshots/(?P<revision>\d+)/pdf')
    def snapshot_pdf(self, request, month=None, revision=None):
        report = self._report()
        snap = report.snapshots.filter(revision_number=revision).first() if report else None
        if snap is None or snap.pdf_status != PdfStatus.READY:
            return not_found('The PDF is not ready.')
        response = FileResponse(snap.pdf.open('rb'), content_type='application/pdf',
                                filename=f'OHS-report-{report.month:%Y-%m}-rev{snap.revision_number}.pdf')
        response['Cache-Control'] = 'private, no-store'
        return response

    @action(detail=True, methods=['post'], url_path=r'snapshots/(?P<revision>\d+)/retry-pdf')
    def retry_pdf(self, request, month=None, revision=None):
        if not self._manager():
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        report = self._report()
        snap = report.snapshots.filter(revision_number=revision).first() if report else None
        if snap is None:
            return not_found()
        if snap.pdf_status != PdfStatus.READY:
            from .tasks import render_snapshot_pdf
            snap.pdf_status = PdfStatus.PENDING
            snap.save(update_fields=['pdf_status'])
            render_snapshot_pdf.delay(str(snap.id))
        return Response(snapshot_summary(ReportSnapshot.objects.get(pk=snap.pk)))
