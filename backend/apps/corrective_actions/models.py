import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone

from .constants import (
    CAStatus, CAPriority, CAType, CASource, EffectivenessRating,
    Responsibility, EffectivenessRequirement, NotificationMethod, SiteVerificationOutcome,
)


class CorrectiveActionQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_deleted=False)

    def for_organization(self, organization):
        return self.filter(organization=organization)


class CorrectiveActionManager(models.Manager):
    def get_queryset(self):
        return CorrectiveActionQuerySet(self.model, using=self._db)

    def active(self):
        return self.get_queryset().active()

    def for_organization(self, organization):
        return self.get_queryset().for_organization(organization)


class CorrectiveAction(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'core.Organization',
        on_delete=models.CASCADE,
        related_name='corrective_actions',
    )

    # Auto-generated human-readable reference (e.g. CA-2024-0001)
    reference_number = models.CharField(max_length=20, unique=True, blank=True, db_index=True)

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')

    action_type = models.CharField(
        max_length=20, choices=CAType.choices, default=CAType.CORRECTIVE,
    )
    priority = models.CharField(
        max_length=10, choices=CAPriority.choices, default=CAPriority.MEDIUM,
    )
    status = models.CharField(
        max_length=20, choices=CAStatus.choices, default=CAStatus.OPEN, db_index=True,
    )

    # Source
    source_type = models.CharField(
        max_length=20, choices=CASource.choices, default=CASource.OTHER,
    )
    source_investigation = models.ForeignKey(
        'investigations.Investigation',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='corrective_actions',
    )
    source_incident = models.ForeignKey(
        'incidents.Incident',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='corrective_actions',
    )
    source_audit_finding = models.ForeignKey(
        'audits.AuditFinding',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='source_for_actions',
    )
    # A HIRA row (GPS-HSP-612); the field name is kept from the original workflow.
    source_risk_assessment = models.ForeignKey(
        'risk_assessments.Hazard',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='corrective_actions',
    )
    source_legal_review = models.ForeignKey(
        'legal.Requirement',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='corrective_actions',
    )
    source_objective = models.ForeignKey(
        'objectives.Objective',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='corrective_actions',
    )
    source_issue = models.ForeignKey(
        'observations.Issue',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='corrective_actions',
    )
    # The ID the action had in the register it came from (e.g. ACT-LEG-001), so a re-import matches it.
    source_reference = models.CharField(max_length=40, blank=True, default='')
    source_context_risk = models.ForeignKey(
        'context.RiskOrOpportunity',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='corrective_actions',
    )

    # Responsibility: internal to GPS, or external (client / site owner). For
    # external actions GPS keeps a follow-up owner who records notifications
    # and verifies the correction on site; notification alone never completes it.
    responsibility = models.CharField(
        max_length=10, choices=Responsibility.choices, default=Responsibility.INTERNAL,
    )
    external_party = models.CharField(max_length=255, blank=True, default='')
    follow_up_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='followed_up_corrective_actions',
    )

    # Assignment
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_corrective_actions',
    )

    # Content
    planned_action = models.TextField(blank=True, default='')
    implementation_notes = models.TextField(blank=True, default='')
    implementation_evidence = models.TextField(blank=True, default='')

    # Dates
    target_date = models.DateField(null=True, blank=True)
    implementation_date = models.DateField(null=True, blank=True)

    # Completion (by whoever did the work) and HSE verification are separate.
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='completed_corrective_actions',
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='verified_corrective_actions',
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_notes = models.TextField(blank=True, default='')

    # Effectiveness: required by default; "not applicable" needs a reason.
    effectiveness_requirement = models.CharField(
        max_length=20,
        choices=EffectivenessRequirement.choices,
        default=EffectivenessRequirement.REQUIRED,
    )
    effectiveness_na_reason = models.TextField(blank=True, default='')

    # Closure
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='closed_corrective_actions',
    )
    closed_at = models.DateTimeField(null=True, blank=True)

    # Audit
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_corrective_actions',
    )
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='deleted_corrective_actions',
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CorrectiveActionManager()

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organization', 'status']),
            models.Index(fields=['organization', 'is_deleted']),
            models.Index(fields=['assigned_to', 'status']),
        ]

    def __str__(self):
        return f"{self.reference_number} — {self.title}"

    def save(self, *args, **kwargs):
        if not self.reference_number:
            self.reference_number = self._generate_reference()
        super().save(*args, **kwargs)

    def _generate_reference(self) -> str:
        year = timezone.now().year
        prefix = f"CA-{year}-"
        last = (
            CorrectiveAction.objects
            .filter(reference_number__startswith=prefix)
            .order_by('-reference_number')
            .values_list('reference_number', flat=True)
            .first()
        )
        if last:
            try:
                seq = int(last.split('-')[-1]) + 1
            except (ValueError, IndexError):
                seq = 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"

    @property
    def is_overdue(self) -> bool:
        # Overdue means the work is late; completed and verified work is not.
        if self.target_date and self.status in (CAStatus.OPEN, CAStatus.IN_PROGRESS, CAStatus.REOPENED):
            return self.target_date < timezone.now().date()
        return False

    def worked_by(self, user) -> bool:
        """Assignee, creator or GPS follow-up owner."""
        return user.id in (self.assigned_to_id, self.created_by_id, self.follow_up_owner_id)


class CorrectiveActionStatusHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    corrective_action = models.ForeignKey(
        CorrectiveAction,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    organization = models.ForeignKey(
        'core.Organization',
        on_delete=models.CASCADE,
        related_name='ca_status_history',
    )
    from_status = models.CharField(max_length=20, blank=True, default='')
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='ca_status_changes',
    )
    comment = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.corrective_action.reference_number}: {self.from_status} → {self.to_status}"


class EffectivenessReview(models.Model):
    """
    Records a single effectiveness review event for a corrective action.
    Multiple reviews are possible if the CA cycles back to in_progress.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    corrective_action = models.ForeignKey(
        CorrectiveAction,
        on_delete=models.CASCADE,
        related_name='effectiveness_reviews',
    )
    organization = models.ForeignKey(
        'core.Organization',
        on_delete=models.CASCADE,
        related_name='effectiveness_reviews',
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='effectiveness_reviews_conducted',
    )
    review_date = models.DateField()
    rating = models.CharField(max_length=25, choices=EffectivenessRating.choices)
    evidence_description = models.TextField(blank=True, default='')
    notes = models.TextField(blank=True, default='')
    next_review_date = models.DateField(
        null=True, blank=True,
        help_text='Required when rating is Partially Effective or Not Effective.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-review_date', '-created_at']

    def __str__(self):
        return (
            f"{self.corrective_action.reference_number} — "
            f"{self.get_rating_display()} on {self.review_date}"
        )


class ExternalNotification(models.Model):
    """
    A record that the external responsible party was told about an action.
    Evidence only: recording a notification never changes the action's status.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'core.Organization', on_delete=models.CASCADE, related_name='ca_external_notifications',
    )
    corrective_action = models.ForeignKey(
        CorrectiveAction, on_delete=models.CASCADE, related_name='external_notifications',
    )
    notified_party = models.CharField(max_length=255)
    method = models.CharField(max_length=10, choices=NotificationMethod.choices)
    notified_on = models.DateField()
    notes = models.TextField(blank=True, default='')
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-notified_on', '-created_at']


class SiteVerification(models.Model):
    """
    GPS site visit checking whether an external party corrected the issue.
    A "corrected" outcome completes the action; HSE verification and closure follow.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'core.Organization', on_delete=models.CASCADE, related_name='ca_site_verifications',
    )
    corrective_action = models.ForeignKey(
        CorrectiveAction, on_delete=models.CASCADE, related_name='site_verifications',
    )
    visited_on = models.DateField()
    outcome = models.CharField(max_length=15, choices=SiteVerificationOutcome.choices)
    notes = models.TextField(blank=True, default='')
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='ca_site_verifications',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-visited_on', '-created_at']
