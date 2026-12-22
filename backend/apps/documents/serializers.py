from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import JobRole
from apps.core.serializers import TenantScopedSerializerMixin
from .constants import (
    DEFAULT_TECHNICAL_REVIEW_LABEL,
    REVIEW_DUE_SOON_DAYS,
    RevisionState,
    RevisionStatus,
    TECHNICAL_REVIEW_LABEL,
)
from .models import (
    ControlledCopy,
    DistributionRecord,
    Document,
    DocumentChangeRequest,
    DocumentControlSettings,
    DocumentHistory,
    DocumentReview,
    DocumentRevision,
    Record,
    RecordClass,
    RecordFile,
)
from .services import RevisionInfo, is_controller, revision_states, sees_register


class PersonSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    full_name = serializers.CharField(read_only=True)


def _user(context):
    request = context.get('request')
    return getattr(request, 'user', None)


# ── Revisions ─────────────────────────────────────────────────────────────────

class RevisionSerializer(serializers.ModelSerializer):
    """
    A revision as the viewer may see it. Approval evidence, the source file and
    cancellation details are shown to document controllers only.
    """
    state = serializers.SerializerMethodField()
    state_display = serializers.SerializerMethodField()
    superseded_on = serializers.SerializerMethodField()
    change_type_display = serializers.CharField(source='get_change_type_display', read_only=True)
    has_file = serializers.SerializerMethodField()
    has_content = serializers.SerializerMethodField()
    ohs_reviewer = PersonSerializer(read_only=True)
    released_by = PersonSerializer(read_only=True)
    approval_recorded_by = PersonSerializer(read_only=True)
    change_request_reference = serializers.CharField(source='change_request.reference_number', read_only=True, default=None)
    distribution_count = serializers.IntegerField(source='distribution.count', read_only=True)

    CONTROLLER_ONLY = (
        'source_file_name', 'approval_evidence_name', 'approval_recorded_by', 'approval_recorded_at',
        'cancel_reason', 'distribution_count',
    )

    class Meta:
        model = DocumentRevision
        fields = [
            'id', 'document', 'revision_number', 'edition', 'status', 'state', 'state_display', 'superseded_on',
            'change_type', 'change_type_display', 'change_summary', 'change_request_reference', 'author_name',
            'author_role', 'prepared_on', 'has_content', 'has_file', 'file_name', 'file_size', 'file_sha256', 'source_file_name',
            'technical_reviewer_name', 'technical_reviewer_role', 'technical_reviewed_on',
            'ohs_reviewer', 'ohs_reviewed_on', 'approver_name', 'approver_role', 'approved_on',
            'delegation_reference', 'approval_evidence_name', 'approval_recorded_by', 'approval_recorded_at',
            'effective_date', 'review_due', 'valid_until', 'released_by', 'released_at',
            'cancel_reason', 'distribution_count', 'created_at',
        ]
        read_only_fields = fields

    def _info(self, obj) -> RevisionInfo:
        states = self.context.get('states')
        if states is None or obj.id not in states:
            states = revision_states(obj.document)
        return states.get(obj.id, RevisionInfo(obj.status))

    def get_state(self, obj):
        return self._info(obj).state

    def get_state_display(self, obj):
        return RevisionState(self._info(obj).state).label

    def get_superseded_on(self, obj):
        return self._info(obj).superseded_on

    def get_has_file(self, obj):
        return bool(obj.file)

    def get_has_content(self, obj):
        return obj.content is not None

    def to_representation(self, obj):
        data = super().to_representation(obj)
        user = _user(self.context)
        if not (user and is_controller(user)):
            for field in self.CONTROLLER_ONLY:
                data.pop(field, None)
        return data


class RevisionUpdateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = DocumentRevision
        fields = ['change_type', 'change_summary', 'author_name', 'author', 'author_role', 'prepared_on', 'edition',
                  'technical_reviewer_name', 'technical_reviewer_role', 'technical_reviewed_on']


class UploadSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=['file', 'source'])
    file = serializers.FileField()


class ApprovalSerializer(TenantScopedSerializerMixin, serializers.Serializer):
    technical_reviewer_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    technical_reviewer_role = serializers.CharField(required=False, allow_blank=True, max_length=120)
    technical_reviewed_on = serializers.DateField(required=False, allow_null=True)
    ohs_reviewed_on = serializers.DateField(required=False, allow_null=True)
    approver_name = serializers.CharField(max_length=150)
    approver_role = serializers.CharField(max_length=120)
    approved_on = serializers.DateField()
    delegation_reference = serializers.CharField(required=False, allow_blank=True, max_length=255)
    evidence = serializers.FileField(required=False)


class ReleaseSerializer(serializers.Serializer):
    effective_date = serializers.DateField()
    valid_until = serializers.DateField(required=False, allow_null=True)
    notify = serializers.BooleanField(default=True)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=True)


class DistributionSerializer(serializers.ModelSerializer):
    recorded_by = PersonSerializer(read_only=True)
    method_display = serializers.CharField(source='get_method_display', read_only=True)

    class Meta:
        model = DistributionRecord
        fields = ['id', 'recipient', 'recipient_name', 'method', 'method_display', 'note', 'recorded_by', 'created_at']
        read_only_fields = ['id', 'method_display', 'recorded_by', 'created_at']


class DistributionCreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = DistributionRecord
        fields = ['recipient', 'recipient_name', 'method', 'note']
        extra_kwargs = {'recipient_name': {'required': False, 'allow_blank': True}}


# ── Documents ─────────────────────────────────────────────────────────────────

class DocumentStubSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ['id', 'doc_number', 'title', 'category']
        read_only_fields = fields


class DocumentListSerializer(serializers.ModelSerializer):
    """
    Register row. ``current`` is what staff use today; ``pending`` is the next
    revision in preparation or scheduled (shown to register viewers only).
    """
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    owner = PersonSerializer(read_only=True)
    site_name = serializers.CharField(source='site.name', read_only=True, default=None)
    parent = DocumentStubSerializer(read_only=True)
    audience = serializers.SerializerMethodField()
    current = serializers.SerializerMethodField()
    pending = serializers.SerializerMethodField()
    review_status = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            'id', 'doc_number', 'title', 'category', 'category_display', 'legacy_id', 'parent',
            'owner_role', 'owner', 'approval_authority', 'issuer', 'site_name', 'customer_project',
            'audience_all', 'audience', 'is_withdrawn', 'current', 'pending', 'review_status', 'updated_at',
        ]
        read_only_fields = fields

    def _states(self, obj):
        cache = self.context.setdefault('_state_cache', {})
        if obj.id not in cache:
            revisions = list(obj.revisions.all())
            cache[obj.id] = (revisions, revision_states(obj, revisions, self.context.get('today')))
        return cache[obj.id]

    def _in_state(self, obj, *states):
        revisions, info = self._states(obj)
        return [r for r in revisions if info[r.id].state in states]

    def get_audience(self, obj):
        return [] if obj.audience_all else [r.name for r in obj.audience_job_roles.all()]

    def get_current(self, obj):
        found = self._in_state(obj, RevisionState.CURRENT, RevisionState.EXPIRED, RevisionState.WITHDRAWN)
        if not found:
            return None
        r = found[0]
        _, info = self._states(obj)
        return {
            'id': str(r.id), 'revision_number': r.revision_number, 'edition': r.edition, 'state': info[r.id].state,
            'effective_date': r.effective_date, 'review_due': r.review_due, 'valid_until': r.valid_until,
            'has_file': bool(r.file),
        }

    def get_pending(self, obj):
        user = _user(self.context)
        if not (user and sees_register(user)):
            return None
        found = self._in_state(obj, RevisionState.DRAFT, RevisionState.APPROVED, RevisionState.SCHEDULED)
        if not found:
            return None
        r = max(found, key=lambda x: x.revision_number)
        _, info = self._states(obj)
        return {'id': str(r.id), 'revision_number': r.revision_number, 'edition': r.edition,
                'state': info[r.id].state, 'effective_date': r.effective_date}

    def get_review_status(self, obj):
        current = self.get_current(obj)
        if not current or current['state'] != RevisionState.CURRENT or not current['review_due']:
            return None
        today = self.context.get('today') or timezone.localdate()
        if current['review_due'] < today:
            return 'overdue'
        return 'due_soon' if current['review_due'] <= today + timedelta(days=REVIEW_DUE_SOON_DAYS) else None


class ReviewSerializer(serializers.ModelSerializer):
    recorded_by = PersonSerializer(read_only=True)
    trigger_display = serializers.CharField(source='get_trigger_display', read_only=True)
    outcome_display = serializers.CharField(source='get_outcome_display', read_only=True)
    revision_number = serializers.IntegerField(source='revision.revision_number', read_only=True)

    class Meta:
        model = DocumentReview
        fields = ['id', 'revision_number', 'reviewed_on', 'reviewer_name', 'trigger', 'trigger_display',
                  'outcome', 'outcome_display', 'note', 'next_review_due', 'recorded_by', 'created_at']
        read_only_fields = ['id', 'revision_number', 'trigger_display', 'outcome_display', 'next_review_due',
                            'recorded_by', 'created_at']


class CopySerializer(serializers.ModelSerializer):
    medium_display = serializers.CharField(source='get_medium_display', read_only=True)
    revision_number = serializers.IntegerField(source='revision.revision_number', read_only=True)
    authorized_by = PersonSerializer(read_only=True)
    needs_replacing = serializers.SerializerMethodField()

    class Meta:
        model = ControlledCopy
        fields = ['id', 'copy_number', 'revision', 'revision_number', 'medium', 'medium_display', 'holder_name',
                  'holder', 'location', 'issued_on', 'replacement_arrangement', 'authorized_by',
                  'withdrawn_on', 'withdrawal_note', 'needs_replacing']
        read_only_fields = fields

    def get_needs_replacing(self, obj):
        if obj.withdrawn_on:
            return False
        states = self.context.get('states') or revision_states(obj.document)
        return states.get(obj.revision_id, RevisionInfo('')).state not in (RevisionState.CURRENT, RevisionState.SCHEDULED)


class CopyCreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = ControlledCopy
        fields = ['revision', 'medium', 'holder_name', 'holder', 'location', 'issued_on', 'replacement_arrangement']


class HistorySerializer(serializers.ModelSerializer):
    actor = PersonSerializer(read_only=True)
    event_display = serializers.CharField(source='get_event_display', read_only=True)

    class Meta:
        model = DocumentHistory
        fields = ['id', 'event', 'event_display', 'actor', 'comment', 'created_at']
        read_only_fields = fields


class ChangeRequestSerializer(serializers.ModelSerializer):
    requested_by = PersonSerializer(read_only=True)
    decided_by = PersonSerializer(read_only=True)
    document = DocumentStubSerializer(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    proposed_category_display = serializers.CharField(source='get_proposed_category_display', read_only=True)

    class Meta:
        model = DocumentChangeRequest
        fields = ['id', 'reference_number', 'document', 'proposed_title', 'proposed_category',
                  'proposed_category_display', 'description', 'status', 'status_display', 'requested_by',
                  'created_at', 'decided_by', 'decided_at', 'decision_note']
        read_only_fields = fields


class ChangeRequestCreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = DocumentChangeRequest
        fields = ['document', 'proposed_title', 'proposed_category', 'description']


class DocumentDetailSerializer(DocumentListSerializer):
    record_class = serializers.SerializerMethodField()
    children = serializers.SerializerMethodField()
    revisions = serializers.SerializerMethodField()
    reviews = serializers.SerializerMethodField()
    copies = serializers.SerializerMethodField()
    change_requests = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    history_entries = serializers.SerializerMethodField()
    technical_review_label = serializers.SerializerMethodField()
    audience_job_roles = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    withdrawn_by = PersonSerializer(read_only=True)

    class Meta(DocumentListSerializer.Meta):
        fields = DocumentListSerializer.Meta.fields + [
            'review_period_months', 'master_location', 'record_class', 'external_url', 'site',
            'audience_job_roles', 'withdrawn_at', 'withdrawn_by', 'withdrawal_reason', 'created_at',
            'children', 'revisions', 'reviews', 'copies', 'change_requests', 'history', 'history_entries',
            'technical_review_label',
        ]
        read_only_fields = fields

    def _controller(self):
        user = _user(self.context)
        return bool(user and is_controller(user))

    def get_record_class(self, obj):
        rc = obj.record_class
        return {'id': str(rc.id), 'name': rc.name, 'retention_rule': rc.retention_rule} if rc else None

    def get_children(self, obj):
        return DocumentStubSerializer(obj.children.filter(is_withdrawn=False), many=True).data

    def get_revisions(self, obj):
        """Controllers see every revision; register viewers see the history; members see the current one."""
        revisions, info = self._states(obj)
        user = _user(self.context)
        if self._controller():
            visible = revisions
        elif user and sees_register(user):
            visible = [r for r in revisions if r.status != RevisionStatus.CANCELLED]
        else:
            visible = [r for r in revisions if info[r.id].state == RevisionState.CURRENT]
        context = {**self.context, 'states': info}
        return RevisionSerializer(sorted(visible, key=lambda r: -r.revision_number), many=True, context=context).data

    def get_reviews(self, obj):
        return ReviewSerializer(obj.reviews.select_related('revision', 'recorded_by'), many=True).data

    def get_copies(self, obj):
        if not self._controller():
            return None
        _, info = self._states(obj)
        return CopySerializer(obj.controlled_copies.select_related('revision', 'authorized_by'), many=True,
                              context={'states': info}).data

    def get_change_requests(self, obj):
        if not self._controller():
            return None
        return ChangeRequestSerializer(
            obj.change_requests.select_related('requested_by', 'decided_by'), many=True,
        ).data

    def get_history(self, obj):
        if not self._controller():
            return None
        return HistorySerializer(obj.history.select_related('actor')[:200], many=True).data

    def get_history_entries(self, obj):
        """Revision history rows from before the app (imported from the Word cover)."""
        return [
            {'revision': e.revision_label, 'date': e.entry_date, 'description': e.description,
             'prepared_by': e.prepared_by, 'reviewed_by': e.reviewed_by, 'approved_by': e.approved_by}
            for e in obj.history_entries.all()
        ]

    def get_technical_review_label(self, obj):
        return TECHNICAL_REVIEW_LABEL.get(obj.category, DEFAULT_TECHNICAL_REVIEW_LABEL)


class DocumentWriteSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    audience_job_roles = serializers.PrimaryKeyRelatedField(many=True, queryset=JobRole.objects.all(), required=False)
    change_request = serializers.PrimaryKeyRelatedField(
        queryset=DocumentChangeRequest.objects.all(), required=False, allow_null=True, write_only=True,
    )

    class Meta:
        model = Document
        fields = [
            'doc_number', 'title', 'category', 'legacy_id', 'parent', 'owner_role', 'owner', 'approval_authority',
            'review_period_months', 'master_location', 'record_class', 'audience_all', 'audience_job_roles',
            'issuer', 'external_url', 'site', 'customer_project', 'change_request',
        ]
        extra_kwargs = {'doc_number': {'validators': []}}


class SettingsSerializer(serializers.ModelSerializer):
    has_logo = serializers.SerializerMethodField()

    class Meta:
        model = DocumentControlSettings
        fields = ['id_prefix', 'review_period_months', 'has_logo', 'updated_at']
        read_only_fields = ['has_logo', 'updated_at']

    def get_has_logo(self, obj):
        return bool(obj.logo)


class ContentSerializer(serializers.Serializer):
    content = serializers.JSONField()


class LogoSerializer(serializers.Serializer):
    file = serializers.FileField()


class ImportDocxSerializer(serializers.Serializer):
    """Upload a Word file; ``apply`` false gives the preview only."""
    file = serializers.FileField()
    approved_pdf = serializers.FileField(required=False)
    apply = serializers.BooleanField(default=False)
    title = serializers.CharField(required=False, allow_blank=True, max_length=255)
    change_summary = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    approved_on = serializers.DateField(required=False, allow_null=True)
    effective_date = serializers.DateField(required=False, allow_null=True)
    prepared_on = serializers.DateField(required=False, allow_null=True)
    reviewed_on = serializers.DateField(required=False, allow_null=True)


# ── Records ───────────────────────────────────────────────────────────────────

class RecordClassSerializer(serializers.ModelSerializer):
    record_count = serializers.IntegerField(source='records.count', read_only=True)

    class Meta:
        model = RecordClass
        fields = ['id', 'name', 'description', 'owner_role', 'storage_location', 'retention_months',
                  'retention_rule', 'basis', 'disposal_method', 'is_active', 'record_count', 'updated_at']
        read_only_fields = ['id', 'record_count', 'updated_at']


class RecordFileSerializer(serializers.ModelSerializer):
    uploaded_by = PersonSerializer(read_only=True)
    available = serializers.SerializerMethodField()

    class Meta:
        model = RecordFile
        fields = ['id', 'file_name', 'content_type', 'size', 'sha256', 'corrects', 'correction_note',
                  'uploaded_by', 'created_at', 'available']
        read_only_fields = fields

    def get_available(self, obj):
        return bool(obj.file)


class RecordSerializer(serializers.ModelSerializer):
    record_class_name = serializers.CharField(source='record_class.name', read_only=True)
    form = DocumentStubSerializer(read_only=True)
    site_name = serializers.CharField(source='site.name', read_only=True, default=None)
    files = RecordFileSerializer(many=True, read_only=True)
    created_by = PersonSerializer(read_only=True)
    disposed_by = PersonSerializer(read_only=True)

    class Meta:
        model = Record
        fields = ['id', 'reference_number', 'record_class', 'record_class_name', 'form', 'title', 'record_date',
                  'site', 'site_name', 'job_reference', 'responsible_name', 'retain_until', 'created_by',
                  'created_at', 'disposed_at', 'disposed_by', 'disposal_authorized_by', 'disposal_note', 'files']
        read_only_fields = fields


class RecordCreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)

    class Meta:
        model = Record
        fields = ['record_class', 'form', 'title', 'record_date', 'site', 'job_reference', 'responsible_name', 'file']


class CorrectionSerializer(serializers.Serializer):
    corrects = serializers.UUIDField()
    note = serializers.CharField(allow_blank=True)
    file = serializers.FileField()


class DisposalSerializer(serializers.Serializer):
    authorized_by = serializers.CharField(allow_blank=True)
    note = serializers.CharField(allow_blank=True, required=False, default='')
