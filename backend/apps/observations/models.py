import uuid

from django.conf import settings
from django.db import models

from .constants import IssueStatus, ObservationType, PIStatus


def pi_photo_upload_path(instance, filename):
    return f"organizations/{instance.organization_id}/potential-incidents/{instance.potential_incident_id}/{filename}"


class Issue(models.Model):
    """
    One real-world hazard or problem. Several accepted potential incidents
    (duplicates) can point to the same issue, which carries the shared actions.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='issues')
    reference_number = models.CharField(max_length=20, db_index=True)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    observation_type = models.CharField(max_length=20, choices=ObservationType.choices)
    site = models.ForeignKey('core.Site', null=True, blank=True, on_delete=models.SET_NULL, related_name='issues')
    location_detail = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=IssueStatus.choices, default=IssueStatus.OPEN, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    closure_note = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'reference_number'], name='uniq_issue_ref_per_org'),
        ]

    def __str__(self):
        return f"{self.reference_number} — {self.title}"


class PotentialIncident(models.Model):
    """
    A staff observation (unsafe act or condition, near miss, quality). Only
    accepted reports earn credit, in the month they were submitted.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'core.Organization', on_delete=models.CASCADE, related_name='potential_incidents',
    )
    reference_number = models.CharField(max_length=20, db_index=True)
    # Generated on the reporter's device; a retried submission with the same
    # id returns the original report instead of creating (and crediting) another.
    client_submission_id = models.UUIDField()
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='potential_incidents',
    )

    observation_type = models.CharField(max_length=20, choices=ObservationType.choices)
    impacts = models.JSONField(default=list, blank=True)
    title = models.CharField(max_length=255)
    description = models.TextField()
    immediate_action = models.TextField(blank=True)
    site = models.ForeignKey(
        'core.Site', null=True, blank=True, on_delete=models.SET_NULL, related_name='potential_incidents',
    )
    location_detail = models.CharField(max_length=255, blank=True)
    occurred_at = models.DateTimeField()
    submitted_at = models.DateTimeField(auto_now_add=True)
    credit_month = models.DateField(help_text='First day of the month the report was submitted in.')

    status = models.CharField(max_length=20, choices=PIStatus.choices, default=PIStatus.SUBMITTED, db_index=True)
    issue = models.ForeignKey(
        Issue, null=True, blank=True, on_delete=models.PROTECT, related_name='potential_incidents',
    )
    # True when the report was accepted onto an issue that already existed.
    is_duplicate = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    # Info request or rejection reason; shown to the reporter.
    review_note = models.TextField(blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-submitted_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'reference_number'], name='uniq_pi_ref_per_org'),
            models.UniqueConstraint(fields=['reported_by', 'client_submission_id'], name='uniq_pi_client_submission'),
        ]
        indexes = [
            models.Index(fields=['organization', 'status']),
            models.Index(fields=['organization', 'credit_month', 'status']),
        ]

    def __str__(self):
        return f"{self.reference_number} — {self.title}"


class PIPhoto(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    potential_incident = models.ForeignKey(PotentialIncident, on_delete=models.CASCADE, related_name='photos')
    # Retried uploads of the same photo return the stored one.
    client_upload_id = models.UUIDField()
    file = models.FileField(upload_to=pi_photo_upload_path, max_length=255)
    content_type = models.CharField(max_length=50)
    size = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        constraints = [
            models.UniqueConstraint(fields=['potential_incident', 'client_upload_id'], name='uniq_pi_photo_upload'),
        ]


class PIStatusHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    potential_incident = models.ForeignKey(PotentialIncident, on_delete=models.CASCADE, related_name='status_history')
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class PITarget(models.Model):
    """
    Accepted PIs expected per member per month. ``job_role`` null is the
    default for members whose job role has no target of its own. Changes are
    effective-dated (from the first of a month) so past months keep the
    target that applied.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='pi_targets')
    job_role = models.ForeignKey(
        'accounts.JobRole', null=True, blank=True, on_delete=models.PROTECT, related_name='pi_targets',
    )
    monthly_target = models.PositiveSmallIntegerField()
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-effective_from']
        constraints = [
            models.CheckConstraint(
                check=models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=models.F('effective_from')),
                name='pi_target_dates_ordered',
            ),
        ]
