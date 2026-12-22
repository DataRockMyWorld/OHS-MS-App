import mimetypes

from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.capabilities import Capability
from apps.accounts.services import AccessService
from apps.core.permissions import requires
from .constants import RevisionState, RevisionStatus
from .models import (
    ControlledCopy, Document, DocumentChangeRequest, DocumentRevision, Record, RecordClass, RecordFile,
)
from .serializers import (
    ApprovalSerializer, ChangeRequestCreateSerializer, ContentSerializer, ImportDocxSerializer, LogoSerializer, ChangeRequestSerializer, CopyCreateSerializer, CopySerializer,
    CorrectionSerializer, DisposalSerializer, DistributionCreateSerializer, DistributionSerializer,
    DocumentDetailSerializer, DocumentListSerializer, DocumentWriteSerializer, ReasonSerializer, RecordClassSerializer,
    RecordCreateSerializer, RecordSerializer, ReleaseSerializer, ReviewSerializer, RevisionSerializer,
    RevisionUpdateSerializer, SettingsSerializer, UploadSerializer,
)
from .services import (
    ChangeRequestService, DocumentPermissionError, DocumentService, DocumentServiceError, RecordService, attention,
    can_read_revision_file, is_controller, render_revision_pdf, revision_label, revision_states, sees_register,
    title_case,
)
from .docx_import import DocxImportError, parse as parse_docx, to_json as docx_json
from .constants import DOCX_MIME_TYPES, MAX_DOCUMENT_BYTES, PDF_MIME_TYPES
from .pdf_import import parse as parse_pdf


def service_call(fn):
    """Run a service call, translating its errors to HTTP responses."""
    try:
        return fn(), None
    except DocumentPermissionError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except DocumentServiceError as exc:
        return None, Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def serve(field, filename: str, attachment: bool = False):
    """Stream a stored file. Files are never linked directly: access is checked per request."""
    content_type = mimetypes.guess_type(filename)[0] or 'application/octet-stream'
    response = FileResponse(field.open('rb'), content_type=content_type, as_attachment=attachment, filename=filename)
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def not_found():
    return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)


class DocumentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """
    The master document register and external document register. Every member
    can read documents that are in effect (the library); register viewers see
    the whole register; document controllers maintain it.
    """
    permission_classes = [requires(read=None, write=Capability.DOCUMENTS_MAINTAIN)]
    pagination_class = None
    throttle_scope = None  # set per action (uploads)

    def base_queryset(self):
        return (
            Document.objects.filter(organization_id=self.request.user.organization_id)
            .select_related('owner', 'site', 'parent', 'record_class', 'withdrawn_by')
            .prefetch_related('revisions', 'audience_job_roles')
        )

    def get_queryset(self):
        user = self.request.user
        qs = self.base_queryset()
        if not sees_register(user):
            today = timezone.localdate()
            qs = qs.filter(
                is_withdrawn=False, revisions__status=RevisionStatus.RELEASED, revisions__effective_date__lte=today,
            ).distinct()
        return qs

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'today': timezone.localdate()}

    def get_serializer_class(self):
        return DocumentListSerializer if self.action == 'list' else DocumentDetailSerializer

    def list(self, request):
        params = request.query_params
        qs = self.get_queryset()
        if params.get('category'):
            qs = qs.filter(category__in=params['category'].split(','))
        if params.get('external') in ('0', '1'):
            qs = qs.filter(category='external') if params['external'] == '1' else qs.exclude(category='external')
        if params.get('q'):
            term = params['q'].strip()
            qs = qs.filter(Q(doc_number__icontains=term) | Q(title__icontains=term) | Q(legacy_id__icontains=term))
        documents = list(qs)
        if params.get('for_me'):
            role = AccessService.job_role_on(request.user, timezone.localdate())
            documents = [d for d in documents
                         if d.audience_all or (role and role.id in {r.id for r in d.audience_job_roles.all()})]
        rows = self.get_serializer(documents, many=True).data
        if not sees_register(request.user):
            rows = [r for r in rows if r['current'] and r['current']['state'] == RevisionState.CURRENT]
        state = params.get('state')
        if state == 'current':
            rows = [r for r in rows if r['current'] and r['current']['state'] == RevisionState.CURRENT]
        elif state == 'in_preparation':
            rows = [r for r in rows if r['pending']]
        elif state == 'review_due':
            rows = [r for r in rows if r['review_status']]
        elif state == 'withdrawn':
            rows = [r for r in rows if r['is_withdrawn']]
        elif state == 'not_in_effect':
            rows = [r for r in rows if not r['is_withdrawn'] and (not r['current'] or r['current']['state'] != 'current')]
        return Response(rows)

    def _detail(self, document):
        document = self.base_queryset().get(pk=document.pk)
        return Response(DocumentDetailSerializer(document, context=self.get_serializer_context()).data)

    def create(self, request):
        serializer = DocumentWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        change_request = data.pop('change_request', None)
        result, error = service_call(lambda: DocumentService.create(
            organization_id=request.user.organization_id, data=data, by=request.user, change_request=change_request,
        ))
        if error:
            return error
        response = self._detail(result)
        response.status_code = status.HTTP_201_CREATED
        return response

    def partial_update(self, request, pk=None):
        document = self.get_object()
        serializer = DocumentWriteSerializer(document, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop('change_request', None)
        result, error = service_call(lambda: DocumentService.update(document=document, data=data, by=request.user))
        return error or self._detail(result)

    @action(detail=True, methods=['post'])
    def withdraw(self, request, pk=None):
        document = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.withdraw(
            document=document, reason=serializer.validated_data['reason'], by=request.user,
        ))
        return error or self._detail(result)

    @action(detail=True, methods=['post'])
    def revisions(self, request, pk=None):
        """Start the next revision (draft)."""
        document = self.get_object()
        summary = str(request.data.get('change_summary', ''))
        change_type = request.data.get('change_type') or None
        if change_type not in (None, 'substantive', 'editorial'):
            return Response({'detail': 'Unknown change type.'}, status=status.HTTP_400_BAD_REQUEST)
        result, error = service_call(lambda: DocumentService.start_revision(
            document=document, by=request.user, change_summary=summary, change_type=change_type,
        ))
        return error or self._detail(document)

    @action(detail=True, methods=['post'])
    def reviews(self, request, pk=None):
        document = self.get_object()
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.record_review(
            document=document, data=dict(serializer.validated_data), by=request.user,
        ))
        return error or self._detail(document)

    @action(detail=True, methods=['post'])
    def copies(self, request, pk=None):
        document = self.get_object()
        serializer = CopyCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.issue_copy(
            document=document, data=dict(serializer.validated_data), by=request.user,
        ))
        return error or self._detail(document)

    @action(detail=False, methods=['get'], url_path='suggest-number')
    def suggest_number(self, request):
        if not is_controller(request.user):
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        parent = None
        if request.query_params.get('parent'):
            parent = Document.objects.filter(
                organization_id=request.user.organization_id, pk=request.query_params['parent'],
            ).first()
        return Response(DocumentService.suggest_number(
            organization_id=request.user.organization_id, category=request.query_params.get('category', ''),
            parent=parent, clause=request.query_params.get('clause', ''),
        ))

    @action(detail=False, methods=['post'], url_path='import-docx',
            parser_classes=[MultiPartParser, FormParser],
            throttle_classes=[ScopedRateThrottle], throttle_scope='uploads')
    def import_docx(self, request):
        """
        Preview (``apply`` false) or register an approved document from its Word
        file, or from its approved PDF when the Word source is gone (the PDF is
        then also kept as the approval evidence).
        """
        if not request.user.has_capability(Capability.OHS_MANAGE):
            return Response({'detail': 'Only the HSE Manager imports approved documents.'},
                            status=status.HTTP_403_FORBIDDEN)
        serializer = ImportDocxSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        upload = data.pop('file')
        name = upload.name.lower()
        is_pdf = name.endswith('.pdf')
        if not (is_pdf or name.endswith('.docx')) or upload.size > MAX_DOCUMENT_BYTES:
            return Response({'detail': 'Choose a Word file (.docx) or the approved PDF, of 25 MB or less.'},
                            status=status.HTTP_400_BAD_REQUEST)
        allowed = (PDF_MIME_TYPES if is_pdf else DOCX_MIME_TYPES) | {'application/octet-stream'}
        if upload.content_type not in allowed:
            return Response({'detail': 'Choose a Word file (.docx) or the approved PDF.'},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            parsed = parse_pdf(upload) if is_pdf else parse_docx(upload)
        except DocxImportError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if is_pdf:
            upload.seek(0)
        evidence = data.pop('approved_pdf', None) or (upload if is_pdf else None)
        apply = data.pop('apply')
        if not apply:
            preview = docx_json(parsed)
            preview['suggested_title'] = title_case(parsed['title'])
            preview['source'] = 'pdf' if is_pdf else 'docx'
            preview['already_registered'] = Document.objects.filter(
                organization_id=request.user.organization_id, doc_number=parsed['doc_number'],
            ).exists()
            return Response(preview)
        result, error = service_call(lambda: DocumentService.import_docx(
            organization_id=request.user.organization_id, parsed=parsed, by=request.user, overrides=data,
            evidence=evidence, source='PDF' if is_pdf else 'Word',
        ))
        if error:
            return error
        response = self._detail(result)
        response.status_code = status.HTTP_201_CREATED
        return response

    @action(detail=False, methods=['get'])
    def attention(self, request):
        if not is_controller(request.user):
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        return Response(attention(request.user.organization_id))


class RevisionViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Revisions: drafts, approval, release, files. Members can only fetch the current file."""
    permission_classes = [requires(read=None, write=Capability.DOCUMENTS_MAINTAIN)]
    serializer_class = RevisionSerializer
    throttle_scope = None  # set per action (uploads)

    def get_queryset(self):
        return DocumentRevision.objects.filter(organization_id=self.request.user.organization_id).select_related(
            'document', 'ohs_reviewer', 'released_by', 'approval_recorded_by', 'change_request',
        )

    def retrieve(self, request, pk=None):
        revision = self.get_object()
        if not can_read_revision_file(request.user, revision.document, revision):
            return not_found()
        return Response(self.get_serializer(revision).data)

    def _ok(self, revision):
        revision = self.get_queryset().get(pk=revision.pk)
        return Response(RevisionSerializer(revision, context={'request': self.request}).data)

    def partial_update(self, request, pk=None):
        revision = self.get_object()
        serializer = RevisionUpdateSerializer(revision, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.update_revision(
            revision=revision, data=dict(serializer.validated_data), by=request.user,
        ))
        return error or self._ok(result)

    @action(detail=True, methods=['post'], parser_classes=[MultiPartParser, FormParser],
            throttle_classes=[ScopedRateThrottle], throttle_scope='uploads')
    def upload(self, request, pk=None):
        revision = self.get_object()
        serializer = UploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.upload(
            revision=revision, kind=serializer.validated_data['kind'], file=serializer.validated_data['file'],
            by=request.user,
        ))
        return error or self._ok(result)

    @action(detail=True, methods=['post'], url_path='record-approval',
            parser_classes=[MultiPartParser, FormParser, JSONParser],
            throttle_classes=[ScopedRateThrottle], throttle_scope='uploads')
    def record_approval(self, request, pk=None):
        revision = self.get_object()
        serializer = ApprovalSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        evidence = data.pop('evidence', None)
        result, error = service_call(lambda: DocumentService.record_approval(
            revision=revision, data=data, evidence=evidence, by=request.user,
        ))
        return error or self._ok(result)

    @action(detail=True, methods=['post'], url_path='return-to-draft')
    def return_to_draft(self, request, pk=None):
        revision = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.return_to_draft(
            revision=revision, reason=serializer.validated_data['reason'], by=request.user,
        ))
        return error or self._ok(result)

    @action(detail=True, methods=['post'])
    def release(self, request, pk=None):
        revision = self.get_object()
        serializer = ReleaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result, error = service_call(lambda: DocumentService.release(
            revision=revision, effective_date=data['effective_date'], valid_until=data.get('valid_until'),
            notify=data['notify'], by=request.user,
        ))
        return error or self._ok(result)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        revision = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.cancel(
            revision=revision, reason=serializer.validated_data['reason'], by=request.user,
        ))
        return error or self._ok(result)

    @action(detail=True, methods=['get'])
    def file(self, request, pk=None):
        """
        ?kind=file (the controlled PDF), source (editable source) or evidence
        (approval evidence). Members get only the current revision's PDF.
        """
        revision = self.get_object()
        kind = request.query_params.get('kind', 'file')
        if kind == 'file':
            if not revision.file or not can_read_revision_file(request.user, revision.document, revision):
                return not_found()
            name = f'{revision.document.doc_number} Rev {revision.revision_number}.pdf'
            return serve(revision.file, name, attachment=bool(request.query_params.get('download')))
        if not is_controller(request.user):
            return not_found()
        field, name = {
            'source': (revision.source_file, revision.source_file_name),
            'evidence': (revision.approval_evidence, revision.approval_evidence_name),
        }.get(kind, (None, ''))
        if not field:
            return not_found()
        return serve(field, name, attachment=True)

    @action(detail=True, methods=['get', 'put'])
    def content(self, request, pk=None):
        """The text of a revision written in the app (document controllers)."""
        revision = self.get_object()
        if not is_controller(request.user):
            return not_found()
        if request.method == 'GET':
            return Response({'content': revision.content, 'editable': revision.status == RevisionStatus.DRAFT})
        serializer = ContentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.save_content(
            revision=revision, content=serializer.validated_data['content'], by=request.user,
        ))
        return error or Response({'content': result.content, 'editable': True})

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        """The PDF as it prints now: a draft carries the DRAFT mark. Controllers only."""
        revision = self.get_object()
        if not is_controller(request.user):
            return not_found()
        if revision.content is None:
            return not_found()
        result, error = service_call(lambda: render_revision_pdf(revision))
        if error:
            return error
        name = f'{revision.document.doc_number}_Rev{revision_label(revision.revision_number)}_preview.pdf'
        response = HttpResponse(result, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{name}"'
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(detail=True, methods=['get', 'post'])
    def distribution(self, request, pk=None):
        revision = self.get_object()
        if not is_controller(request.user):
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        if request.method == 'GET':
            return Response(DistributionSerializer(revision.distribution.select_related('recorded_by'), many=True).data)
        serializer = DistributionCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.record_distribution(
            revision=revision, data=dict(serializer.validated_data), by=request.user,
        ))
        return error or Response(DistributionSerializer(result).data, status=status.HTTP_201_CREATED)


class ControlledCopyViewSet(viewsets.GenericViewSet):
    permission_classes = [requires(read=Capability.DOCUMENTS_MAINTAIN, write=Capability.DOCUMENTS_MAINTAIN)]

    def get_queryset(self):
        return ControlledCopy.objects.filter(organization_id=self.request.user.organization_id).select_related(
            'document', 'revision',
        )

    @action(detail=True, methods=['post'])
    def withdraw(self, request, pk=None):
        copy = self.get_object()
        note = str(request.data.get('note', ''))
        result, error = service_call(lambda: DocumentService.withdraw_copy(copy=copy, note=note, by=request.user))
        if error:
            return error
        return Response(CopySerializer(result, context={'states': revision_states(result.document)}).data)


class ChangeRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Any member may request a new document or a change; they see their own requests."""
    permission_classes = [requires(read=None, write=None)]
    serializer_class = ChangeRequestSerializer

    def get_queryset(self):
        user = self.request.user
        qs = DocumentChangeRequest.objects.filter(organization_id=user.organization_id).select_related(
            'document', 'requested_by', 'decided_by',
        )
        if not is_controller(user) or self.request.query_params.get('mine'):
            qs = qs.filter(requested_by=user)
        if self.request.query_params.get('status'):
            qs = qs.filter(status__in=self.request.query_params['status'].split(','))
        return qs

    def create(self, request):
        serializer = ChangeRequestCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: ChangeRequestService.submit(
            data=dict(serializer.validated_data), by=request.user,
        ))
        return error or Response(ChangeRequestSerializer(result).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        change_request = self.get_object()
        note = str(request.data.get('note', ''))
        result, error = service_call(lambda: ChangeRequestService.accept(
            request=change_request, by=request.user, note=note,
        ))
        return error or Response(ChangeRequestSerializer(result).data)

    @action(detail=True, methods=['post'])
    def decline(self, request, pk=None):
        change_request = self.get_object()
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: ChangeRequestService.decline(
            request=change_request, by=request.user, reason=serializer.validated_data['reason'],
        ))
        return error or Response(ChangeRequestSerializer(result).data)


class DocumentLogoView(APIView):
    """The logo printed on the cover of documents written in the app."""
    permission_classes = [requires(read=Capability.DOCUMENTS_MAINTAIN, write=Capability.OHS_MANAGE)]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        settings = DocumentService.settings_for(request.user.organization_id)
        if not settings.logo:
            return not_found()
        return serve(settings.logo, settings.logo.name.rsplit('/', 1)[-1])

    def post(self, request):
        serializer = LogoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.set_logo(
            organization_id=request.user.organization_id, file=serializer.validated_data['file'], by=request.user,
        ))
        return error or Response(SettingsSerializer(result).data)


class DocumentSettingsView(APIView):
    """Numbering prefix and default review period. Controllers read; the HSE Manager changes."""
    permission_classes = [requires(read=Capability.DOCUMENTS_MAINTAIN, write=Capability.OHS_MANAGE)]

    def get(self, request):
        return Response(SettingsSerializer(DocumentService.settings_for(request.user.organization_id)).data)

    def patch(self, request):
        serializer = SettingsSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: DocumentService.update_settings(
            organization_id=request.user.organization_id, data=dict(serializer.validated_data), by=request.user,
        ))
        return error or Response(SettingsSerializer(result).data)


class RecordClassViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The records retention schedule."""
    permission_classes = [requires(read=Capability.REGISTERS_VIEW, write=Capability.OHS_MANAGE)]
    serializer_class = RecordClassSerializer
    pagination_class = None

    def get_queryset(self):
        return RecordClass.objects.filter(organization_id=self.request.user.organization_id)

    def create(self, request):
        serializer = RecordClassSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: RecordService.save_class(
            organization_id=request.user.organization_id, data=dict(serializer.validated_data), by=request.user,
        ))
        return error or Response(RecordClassSerializer(result).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        record_class = self.get_object()
        serializer = RecordClassSerializer(record_class, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: RecordService.save_class(
            organization_id=request.user.organization_id, data=dict(serializer.validated_data), by=request.user,
            record_class=record_class,
        ))
        return error or Response(RecordClassSerializer(result).data)


class RecordViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Retained records. Access is limited to members who see all records."""
    permission_classes = [requires(read=Capability.RECORDS_VIEW_ALL, write=Capability.DOCUMENTS_MAINTAIN)]
    serializer_class = RecordSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_scope = None  # set per action (uploads)

    def get_queryset(self):
        qs = Record.objects.filter(organization_id=self.request.user.organization_id).select_related(
            'record_class', 'form', 'site', 'created_by', 'disposed_by',
        ).prefetch_related('files__uploaded_by')
        params = self.request.query_params
        if params.get('record_class'):
            qs = qs.filter(record_class_id=params['record_class'])
        if params.get('form'):
            qs = qs.filter(form_id=params['form'])
        if params.get('q'):
            term = params['q'].strip()
            qs = qs.filter(Q(reference_number__icontains=term) | Q(title__icontains=term)
                           | Q(job_reference__icontains=term))
        if params.get('due_disposal'):
            qs = qs.filter(disposed_at__isnull=True, retain_until__lt=timezone.localdate())
        return qs

    def _ok(self, record, code=status.HTTP_200_OK):
        return Response(RecordSerializer(self.get_queryset().get(pk=record.pk)).data, status=code)

    def get_throttles(self):
        if self.action in ('create', 'correct'):
            self.throttle_scope = 'uploads'
            return [ScopedRateThrottle()]
        return super().get_throttles()

    def create(self, request):
        serializer = RecordCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        file = data.pop('file')
        result, error = service_call(lambda: RecordService.create(
            organization_id=request.user.organization_id, data=data, file=file, by=request.user,
        ))
        return error or self._ok(result, status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def correct(self, request, pk=None):
        record = self.get_object()
        serializer = CorrectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        original = record.files.filter(pk=data['corrects']).first()
        if original is None:
            return not_found()
        result, error = service_call(lambda: RecordService.correct(
            record=record, corrects=original, file=data['file'], note=data['note'], by=request.user,
        ))
        return error or self._ok(record)

    @action(detail=True, methods=['post'])
    def dispose(self, request, pk=None):
        record = self.get_object()
        serializer = DisposalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result, error = service_call(lambda: RecordService.dispose(
            record=record, authorized_by=serializer.validated_data['authorized_by'],
            note=serializer.validated_data['note'], by=request.user,
        ))
        return error or self._ok(result)

    @action(detail=True, methods=['get'], url_path=r'files/(?P<file_id>[0-9a-f-]+)')
    def file(self, request, pk=None, file_id=None):
        record = self.get_object()
        stored = RecordFile.objects.filter(record=record, pk=file_id).first()
        if stored is None or not stored.file:
            return not_found()
        return serve(stored.file, stored.file_name)
