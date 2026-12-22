import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from .constants import (
    ChangeRequestStatus,
    ChangeType,
    CopyMedium,
    DEFAULT_REVIEW_PERIOD_MONTHS,
    DistributionMethod,
    DocumentCategory,
    DocumentEvent,
    ReviewOutcome,
    ReviewTrigger,
    RevisionStatus,
)


def revision_upload_path(instance, filename):
    return (
        f"organizations/{instance.organization_id}/documents/{instance.document_id}/"
        f"rev-{instance.revision_number}/{filename}"
    )


def settings_upload_path(instance, filename):
    return f"organizations/{instance.organization_id}/documents/settings/{filename}"


def record_upload_path(instance, filename):
    return f"organizations/{instance.organization_id}/records/{instance.record_id}/{filename}"


class DocumentControlSettings(models.Model):
    """Per-organization numbering prefix and default review period (HSP-750 §4, §7)."""
    organization = models.OneToOneField(
        'core.Organization', on_delete=models.CASCADE, related_name='document_settings', primary_key=True,
    )
    # e.g. "GPS" → GPS-HSP-750. Empty until the HSE Manager sets it; IDs are then entered by hand.
    id_prefix = models.CharField(max_length=10, blank=True)
    review_period_months = models.PositiveSmallIntegerField(default=DEFAULT_REVIEW_PERIOD_MONTHS)
    # Printed on the cover of documents written in the app (taken from the first imported Word file).
    logo = models.FileField(upload_to=settings_upload_path, max_length=255, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    updated_at = models.DateTimeField(auto_now=True)


class RecordClass(models.Model):
    """A row of the records retention schedule (HSP-750 §8). No blanket period."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='record_classes')
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    owner_role = models.CharField(max_length=120)
    storage_location = models.CharField(max_length=255)
    # Months counted from the record date (or from supersession, for archived
    # master documents). Null when the period is event-based; see retention_rule.
    retention_months = models.PositiveSmallIntegerField(null=True, blank=True)
    retention_rule = models.CharField(max_length=255, help_text='e.g. "5 years after supersession"')
    basis = models.CharField(max_length=255, blank=True, help_text='Law, contract, claims or operational need')
    disposal_method = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'name'], name='uniq_record_class_name'),
        ]

    def __str__(self):
        return self.name


class Document(models.Model):
    """
    A controlled document (or external document) with a permanent ID. The ID
    and title stay the same across revisions; revisions carry the files.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='documents')
    doc_number = models.CharField(max_length=60)
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=30, choices=DocumentCategory.choices, db_index=True)
    # Existing GPS ID kept as a cross-reference during transition (HSP-750 §4).
    legacy_id = models.CharField(max_length=60, blank=True)
    # Forms belong to the procedure or SOP they support.
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='children')

    owner_role = models.CharField(max_length=120)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='owned_documents',
    )
    approval_authority = models.CharField(max_length=120, blank=True)
    review_period_months = models.PositiveSmallIntegerField(default=DEFAULT_REVIEW_PERIOD_MONTHS)
    master_location = models.CharField(max_length=255, blank=True)
    record_class = models.ForeignKey(
        RecordClass, null=True, blank=True, on_delete=models.PROTECT, related_name='documents',
        help_text='Retention for superseded revisions',
    )

    # Who uses it: everyone, or members holding these job roles.
    audience_all = models.BooleanField(default=True)
    audience_job_roles = models.ManyToManyField('accounts.JobRole', blank=True, related_name='documents')

    # External documents (HSP-750 §7) and customer-specific instructions.
    issuer = models.CharField(max_length=255, blank=True)
    external_url = models.URLField(max_length=500, blank=True)
    site = models.ForeignKey('core.Site', null=True, blank=True, on_delete=models.SET_NULL, related_name='documents')
    customer_project = models.CharField(max_length=255, blank=True)

    is_withdrawn = models.BooleanField(default=False, db_index=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdrawn_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    withdrawal_reason = models.TextField(blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['doc_number']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'doc_number'], name='uniq_document_number'),
        ]

    def __str__(self):
        return f"{self.doc_number} — {self.title}"


class DocumentRevision(models.Model):
    """
    One revision of a document. Rev 0 is the first approved issue. Files are
    fixed once approval is recorded; released revisions become current on
    their effective date and superseded when a later one takes effect.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='revisions')
    revision_number = models.PositiveIntegerField()
    # External documents: the issuer's edition (e.g. "2024 edition").
    edition = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=20, choices=RevisionStatus.choices, default=RevisionStatus.DRAFT, db_index=True)
    change_type = models.CharField(max_length=20, choices=ChangeType.choices, default=ChangeType.SUBSTANTIVE)
    change_summary = models.TextField(blank=True, help_text='Changed sections and the reason')
    change_request = models.ForeignKey(
        'DocumentChangeRequest', null=True, blank=True, on_delete=models.SET_NULL, related_name='revisions',
    )
    author_name = models.CharField(max_length=150, blank=True)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    # Footer "Prepared by": the author's role and the date the draft was prepared.
    author_role = models.CharField(max_length=120, blank=True)
    prepared_on = models.DateField(null=True, blank=True)
    # The text, for documents written in the app (sections → blocks, see content.py).
    # Null for documents controlled as uploaded PDFs. Fixed once approval is recorded.
    content = models.JSONField(null=True, blank=True)

    file = models.FileField(upload_to=revision_upload_path, max_length=255, blank=True)
    file_name = models.CharField(max_length=255, blank=True)
    file_size = models.PositiveIntegerField(null=True, blank=True)
    file_sha256 = models.CharField(max_length=64, blank=True)
    source_file = models.FileField(upload_to=revision_upload_path, max_length=255, blank=True)
    source_file_name = models.CharField(max_length=255, blank=True)

    # Approval, recorded by HSE from signatures or traceable electronic approval.
    technical_reviewer_name = models.CharField(max_length=150, blank=True)
    technical_reviewer_role = models.CharField(max_length=120, blank=True)
    technical_reviewed_on = models.DateField(null=True, blank=True)
    ohs_reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    ohs_reviewed_on = models.DateField(null=True, blank=True)
    approver_name = models.CharField(max_length=150, blank=True)
    approver_role = models.CharField(max_length=120, blank=True)
    approved_on = models.DateField(null=True, blank=True)
    delegation_reference = models.CharField(max_length=255, blank=True)
    approval_evidence = models.FileField(upload_to=revision_upload_path, max_length=255, blank=True)
    approval_evidence_name = models.CharField(max_length=255, blank=True)
    approval_recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    approval_recorded_at = models.DateTimeField(null=True, blank=True)

    effective_date = models.DateField(null=True, blank=True)
    review_due = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True, help_text='Temporary instructions only')
    released_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    released_at = models.DateTimeField(null=True, blank=True)

    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-revision_number', '-created_at']
        constraints = [
            # Cancelled drafts give their number back.
            models.UniqueConstraint(
                fields=['document', 'revision_number'], condition=~Q(status='cancelled'),
                name='uniq_live_revision_number',
            ),
            # At most one revision in preparation per document.
            models.UniqueConstraint(
                fields=['document'], condition=Q(status__in=['draft', 'approved']),
                name='one_open_revision_per_document',
            ),
        ]

    def __str__(self):
        return f"{self.document.doc_number} Rev {self.revision_number}"


class RevisionHistoryEntry(models.Model):
    """
    A row of the cover's revision history that predates the app (read from the
    Word file on import). Revisions released in the app add their own rows.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='history_entries')
    revision_label = models.CharField(max_length=10)
    entry_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    prepared_by = models.CharField(max_length=150, blank=True)
    reviewed_by = models.CharField(max_length=150, blank=True)
    approved_by = models.CharField(max_length=150, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position']

    def __str__(self):
        return f"{self.document.doc_number} Rev {self.revision_label}"


class DocumentReview(models.Model):
    """Periodic or triggered review. A no-change review moves the next review date (HSP-750 §7)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='reviews')
    revision = models.ForeignKey(DocumentRevision, on_delete=models.PROTECT, related_name='reviews')
    reviewed_on = models.DateField()
    reviewer_name = models.CharField(max_length=150)
    trigger = models.CharField(max_length=20, choices=ReviewTrigger.choices, default=ReviewTrigger.PERIODIC)
    outcome = models.CharField(max_length=20, choices=ReviewOutcome.choices)
    note = models.TextField(blank=True)
    next_review_due = models.DateField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-reviewed_on', '-created_at']


class DocumentChangeRequest(models.Model):
    """Document change request (GPS-HSF-750-01): any member may ask for a new document or a change."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='document_change_requests')
    reference_number = models.CharField(max_length=20, db_index=True)
    # Null for a request for a new document.
    document = models.ForeignKey(
        Document, null=True, blank=True, on_delete=models.PROTECT, related_name='change_requests',
    )
    proposed_title = models.CharField(max_length=255, blank=True)
    proposed_category = models.CharField(max_length=30, choices=DocumentCategory.choices, blank=True)
    description = models.TextField(help_text='What should change, and why')
    status = models.CharField(
        max_length=20, choices=ChangeRequestStatus.choices, default=ChangeRequestStatus.SUBMITTED, db_index=True,
    )
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'reference_number'], name='uniq_dcr_ref_per_org'),
        ]

    def __str__(self):
        return self.reference_number


class ControlledCopy(models.Model):
    """
    A dated printed or offline copy authorized by the HSE Manager where
    connectivity is unreliable (HSP-750 §6). A copy of a revision that is no
    longer current must be replaced or withdrawn.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='controlled_copies')
    revision = models.ForeignKey(DocumentRevision, on_delete=models.PROTECT, related_name='controlled_copies')
    copy_number = models.PositiveIntegerField()
    medium = models.CharField(max_length=10, choices=CopyMedium.choices)
    holder_name = models.CharField(max_length=150)
    holder = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    location = models.CharField(max_length=255, blank=True)
    issued_on = models.DateField()
    replacement_arrangement = models.CharField(max_length=255)
    authorized_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    withdrawn_on = models.DateField(null=True, blank=True)
    withdrawn_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    withdrawal_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['copy_number']
        constraints = [
            models.UniqueConstraint(fields=['document', 'copy_number'], name='uniq_copy_number_per_document'),
        ]


class DistributionRecord(models.Model):
    """Who was given or told about a revision (HSP-750 §6: record recipients)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    revision = models.ForeignKey(DocumentRevision, on_delete=models.CASCADE, related_name='distribution')
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    recipient_name = models.CharField(max_length=150)
    method = models.CharField(max_length=10, choices=DistributionMethod.choices)
    note = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class DocumentHistory(models.Model):
    """Audit trail of every register change."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='history')
    revision = models.ForeignKey(DocumentRevision, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    event = models.CharField(max_length=20, choices=DocumentEvent.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Record(models.Model):
    """
    Retained evidence, e.g. a completed form or a signed toolbox talk sheet
    (HSP-750 §8). Files can't be replaced: a correction adds a file and keeps
    the original. Disposal after the retention period removes the files and
    keeps this entry as the disposal log.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='records')
    reference_number = models.CharField(max_length=20, db_index=True)
    record_class = models.ForeignKey(RecordClass, on_delete=models.PROTECT, related_name='records')
    form = models.ForeignKey(Document, null=True, blank=True, on_delete=models.PROTECT, related_name='records')
    title = models.CharField(max_length=255)
    record_date = models.DateField()
    site = models.ForeignKey('core.Site', null=True, blank=True, on_delete=models.SET_NULL, related_name='records')
    job_reference = models.CharField(max_length=255, blank=True, help_text='Job, station, asset or equipment')
    responsible_name = models.CharField(max_length=150)
    retain_until = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    disposed_at = models.DateTimeField(null=True, blank=True)
    disposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    disposal_authorized_by = models.CharField(max_length=150, blank=True)
    disposal_note = models.TextField(blank=True)

    class Meta:
        ordering = ['-record_date', '-created_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'reference_number'], name='uniq_record_ref_per_org'),
        ]

    def __str__(self):
        return f"{self.reference_number} — {self.title}"


class RecordFile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    record = models.ForeignKey(Record, on_delete=models.CASCADE, related_name='files')
    file = models.FileField(upload_to=record_upload_path, max_length=255, blank=True)
    file_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    # A correction points at the file it corrects; the original stays.
    corrects = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='corrections')
    correction_note = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
