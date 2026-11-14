import uuid

from django.conf import settings
from django.db import models

from .constants import (
    Attendance, CompetenceState, Effectiveness, EventKind, RequirementKind, SessionStatus,
)


def evidence_upload_path(instance, filename):
    return f"organizations/{instance.organization_id}/training/{instance.record.user_id}/{filename}"


class CompetenceRequirement(models.Model):
    """
    Something a role needs: induction, awareness, a course, practical task
    competence, or a licence. Course attendance never establishes competence
    on its own (HSP-720 §4); requirements needing assessment say so.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='competence_requirements')
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=RequirementKind.choices)
    criteria = models.TextField(blank=True, help_text='What must be demonstrated; critical safe steps')
    source = models.CharField(max_length=255, blank=True, help_text='HIRA, law, customer, SOP, manufacturer…')
    requires_assessment = models.BooleanField(default=False)
    requires_authorization = models.BooleanField(default=False)
    critical = models.BooleanField(default=False, help_text='Affects critical controls, binding requirements or emergency roles')
    # Refresher or reassessment interval, set from risk; empty = no fixed expiry.
    validity_months = models.PositiveSmallIntegerField(null=True, blank=True)
    job_roles = models.ManyToManyField('accounts.JobRole', through='RoleRequirement', related_name='competence_requirements')
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'name'], name='uniq_requirement_name'),
        ]

    def __str__(self):
        return self.name


class RoleRequirement(models.Model):
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    job_role = models.ForeignKey('accounts.JobRole', on_delete=models.CASCADE, related_name='+')
    requirement = models.ForeignKey(CompetenceRequirement, on_delete=models.CASCADE, related_name='role_links')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['job_role', 'requirement'], name='uniq_role_requirement'),
        ]


class WorkerApplicability(models.Model):
    """A requirement added for one worker (customer or site specific), or not applicable to them with a reason."""
    APPLIES = 'applies'
    NOT_APPLICABLE = 'not_applicable'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='competence_applicability')
    requirement = models.ForeignKey(CompetenceRequirement, on_delete=models.CASCADE, related_name='applicability')
    applies = models.CharField(max_length=20, choices=[(APPLIES, 'Also required'), (NOT_APPLICABLE, 'Not applicable')])
    reason = models.CharField(max_length=255)
    set_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    set_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'requirement'], name='uniq_worker_applicability'),
        ]


class CompetenceRecord(models.Model):
    """
    One worker against one requirement: training/evidence, competence
    assessment and authorization are kept separately (HSP-720 §4, §8).
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='competence_records')
    requirement = models.ForeignKey(CompetenceRequirement, on_delete=models.CASCADE, related_name='records')

    # Training completed or evidence (certificate, licence) checked.
    completed_on = models.DateField(null=True, blank=True)
    evidence_reference = models.CharField(max_length=255, blank=True)
    completion_session = models.ForeignKey('TrainingSession', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    # When the evidence or competence must be renewed (refresher, reassessment, licence expiry).
    valid_until = models.DateField(null=True, blank=True)

    # Competence assessment (requirements that need one).
    competence_state = models.CharField(max_length=20, choices=CompetenceState.choices, default=CompetenceState.NOT_ASSESSED)
    assessed_on = models.DateField(null=True, blank=True)
    assessor_name = models.CharField(max_length=150, blank=True)
    assessment_method = models.CharField(max_length=20, blank=True)
    assessment_notes = models.TextField(blank=True)
    gap_action = models.TextField(blank=True)
    action_owner = models.CharField(max_length=150, blank=True)
    action_due = models.DateField(null=True, blank=True)

    # Supervision limits or assignment restrictions, checked before dispatch.
    restrictions = models.TextField(blank=True)

    # Operations' permission for independent work, recorded with its scope.
    authorized_on = models.DateField(null=True, blank=True)
    authorized_by_name = models.CharField(max_length=150, blank=True)
    authorization_scope = models.CharField(max_length=255, blank=True)

    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'requirement'], name='uniq_competence_record'),
        ]


class CompetenceEvent(models.Model):
    """History of a record; evidence files (certificates, assessment sheets) attach here and never change."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    record = models.ForeignKey(CompetenceRecord, on_delete=models.CASCADE, related_name='events')
    kind = models.CharField(max_length=20, choices=EventKind.choices)
    summary = models.TextField()
    file = models.FileField(upload_to=evidence_upload_path, max_length=255, blank=True)
    file_name = models.CharField(max_length=255, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class TrainingSession(models.Model):
    """
    A planned or held training event (Training Plan and Tracker). Planned,
    held and verified effective are separate states (HSP-720 §6, §10).
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='training_sessions')
    reference_number = models.CharField(max_length=20, db_index=True)
    title = models.CharField(max_length=255)
    requirements = models.ManyToManyField(CompetenceRequirement, related_name='sessions')
    intended_outcome = models.TextField(blank=True)
    planned_date = models.DateField()
    location = models.CharField(max_length=255, blank=True)
    method = models.CharField(max_length=120, blank=True, help_text='Classroom, on-site demonstration, online…')
    trainer_name = models.CharField(max_length=150, blank=True)
    trainer_competence = models.CharField(max_length=255, blank=True, help_text='Credentials checked')
    status = models.CharField(max_length=10, choices=SessionStatus.choices, default=SessionStatus.PLANNED, db_index=True)
    actual_date = models.DateField(null=True, blank=True)
    follow_up_date = models.DateField(null=True, blank=True, help_text='When workplace application is evaluated')
    effectiveness = models.CharField(max_length=20, choices=Effectiveness.choices, default=Effectiveness.PENDING)
    effectiveness_note = models.TextField(blank=True)
    evaluated_on = models.DateField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-planned_date', '-created_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'reference_number'], name='uniq_training_ref_per_org'),
        ]

    def __str__(self):
        return f"{self.reference_number} — {self.title}"


class SessionAttendee(models.Model):
    session = models.ForeignKey(TrainingSession, on_delete=models.CASCADE, related_name='attendees')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='training_attendance')
    attendance = models.CharField(max_length=10, choices=Attendance.choices, default=Attendance.INVITED)
    note = models.CharField(max_length=255, blank=True)

    TENANT_LOOKUP = 'session__organization_id'

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['session', 'user'], name='uniq_session_attendee'),
        ]
