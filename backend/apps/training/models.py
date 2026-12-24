import uuid

from django.conf import settings
from django.db import models

from .constants import (
    Attendance, Category, CompetenceState, CriticalResult, Decision, Effectiveness, EventKind, Level, Rating,
    RosterStatus, SessionStatus, Verification,
)


def evidence_upload_path(instance, filename):
    return f"organizations/{instance.organization_id}/training/{instance.record.employee_id}/{filename}"


def authorization_upload_path(instance, filename):
    return f"organizations/{instance.organization_id}/training/authorizations/{instance.employee_id}/{filename}"


class Employee(models.Model):
    """
    One person on the GPS roster (GPS-HRF-720-004 Employees sheet). The ID (E001…) is
    permanent and never reused. Most employees have no login; the HSE Manager invites
    them by email, and the login is then linked here.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='employees')
    employee_id = models.CharField(max_length=20)
    name = models.CharField(max_length=150)
    job_role = models.ForeignKey('accounts.JobRole', null=True, blank=True, on_delete=models.PROTECT, related_name='employees')
    previous_role = models.CharField(max_length=150, blank=True)
    roster_status = models.CharField(max_length=10, choices=RosterStatus.choices, default=RosterStatus.ACTIVE)
    duties_location = models.CharField(max_length=255, blank=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='employee_record')
    email = models.EmailField(blank=True)
    invited_at = models.DateTimeField(null=True, blank=True)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['employee_id']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'employee_id'], name='uniq_employee_id_per_org'),
        ]

    def __str__(self):
        return f'{self.employee_id} {self.name}'

    @property
    def full_name(self):
        return self.name


class CompetenceRequirement(models.Model):
    """
    A competency in the catalogue (TR-01…, GPS-HRF-720-004). Competence is verified
    against its criteria; attendance never establishes it (HSP-720 Rev 01 §4).
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='competence_requirements')
    code = models.CharField(max_length=20, blank=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.GENERAL)
    criteria = models.TextField(blank=True, help_text='Verification criteria')
    basis = models.CharField(max_length=255, blank=True, help_text='Basis / approval, e.g. "Proposed — validate"')
    critical = models.BooleanField(default=False, help_text='Affects critical controls, binding requirements or emergency roles')
    # Refresher interval in months; empty or 0 = no fixed refresher.
    validity_months = models.PositiveSmallIntegerField(null=True, blank=True)
    in_programme = models.BooleanField(default=True, help_text='False = excluded from the current programme')
    job_roles = models.ManyToManyField('accounts.JobRole', through='RoleRequirement', related_name='competence_requirements')
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['code', 'name']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'name'], name='uniq_requirement_name'),
            models.UniqueConstraint(fields=['organization', 'code'], condition=~models.Q(code=''),
                                    name='uniq_requirement_code'),
        ]

    def __str__(self):
        return self.name


class RoleRequirement(models.Model):
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    job_role = models.ForeignKey('accounts.JobRole', on_delete=models.CASCADE, related_name='+')
    requirement = models.ForeignKey(CompetenceRequirement, on_delete=models.CASCADE, related_name='role_links')
    level = models.CharField(max_length=1, choices=Level.choices, default=Level.MANDATORY)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['job_role', 'requirement'], name='uniq_role_requirement'),
        ]


class WorkerApplicability(models.Model):
    """
    A requirement added for one employee (an assigned activity for a conditional
    requirement, or a customer or site need), or not applicable to them with a reason.
    """
    APPLIES = 'applies'
    NOT_APPLICABLE = 'not_applicable'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='applicability')
    requirement = models.ForeignKey(CompetenceRequirement, on_delete=models.CASCADE, related_name='applicability')
    applies = models.CharField(max_length=20, choices=[(APPLIES, 'Also required'), (NOT_APPLICABLE, 'Not applicable')])
    reason = models.CharField(max_length=255)
    set_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    set_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['employee', 'requirement'], name='uniq_employee_applicability'),
        ]


class CompetenceRecord(models.Model):
    """
    One employee against one competency: training/evidence and competence assessment
    are kept separately (HSP-720 §4, §8). Task authorization is a TaskAuthorization.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='records')
    requirement = models.ForeignKey(CompetenceRequirement, on_delete=models.CASCADE, related_name='records')
    # Where the current state came from when not entered here (e.g. the workbook assessment).
    source = models.CharField(max_length=255, blank=True)
    # Training Records row ID in the workbook (REC-001…).
    workbook_ref = models.CharField(max_length=20, blank=True)

    # Training completed or evidence (certificate, licence) checked.
    completed_on = models.DateField(null=True, blank=True)
    provider = models.CharField(max_length=150, blank=True, help_text='Provider / method of the training')
    evidence_reference = models.CharField(max_length=255, blank=True)
    completion_session = models.ForeignKey('TrainingSession', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    # When the evidence or competence must be renewed (refresher, reassessment, licence expiry).
    valid_until = models.DateField(null=True, blank=True)

    # Competence assessment (requirements that need one).
    competence_state = models.CharField(max_length=20, choices=CompetenceState.choices, default=CompetenceState.NOT_ASSESSED)
    assessed_on = models.DateField(null=True, blank=True)
    assessor_name = models.CharField(max_length=150, blank=True)
    assessment_method = models.CharField(max_length=60, blank=True)
    assessment_notes = models.TextField(blank=True)
    gap_action = models.TextField(blank=True)
    action_owner = models.CharField(max_length=150, blank=True)
    action_due = models.DateField(null=True, blank=True)

    # Supervision limits or assignment restrictions, checked before dispatch.
    restrictions = models.TextField(blank=True)

    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['employee', 'requirement'], name='uniq_employee_competence_record'),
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
    planned_date = models.DateField(null=True, blank=True)
    # The month is known but not the day (2026 delivery record).
    date_is_month = models.BooleanField(default=False)
    programme_year = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)
    plan_ref = models.CharField(max_length=20, blank=True, help_text='The Plan Register ID as written (TR-01…)')
    target_group = models.CharField(max_length=255, blank=True)
    baseline_gaps = models.PositiveSmallIntegerField(null=True, blank=True)
    budget = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, help_text='GHS')
    # Head counts, where attendance was recorded as numbers rather than names.
    expected_attendance = models.PositiveSmallIntegerField(null=True, blank=True)
    actual_attendance = models.PositiveSmallIntegerField(null=True, blank=True)
    evidence = models.CharField(max_length=255, blank=True)
    location = models.CharField(max_length=255, blank=True)
    method = models.CharField(max_length=120, blank=True, help_text='Classroom, on-site demonstration, online…')
    trainer_name = models.CharField(max_length=150, blank=True)
    trainer_competence = models.CharField(max_length=255, blank=True, help_text='Credentials checked')
    status = models.CharField(max_length=20, choices=SessionStatus.choices, default=SessionStatus.PLANNED, db_index=True)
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
        ordering = ['planned_date', 'created_at']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'reference_number'], name='uniq_training_ref_per_org'),
        ]

    def __str__(self):
        return f"{self.reference_number} — {self.title}"


class SessionAttendee(models.Model):
    session = models.ForeignKey(TrainingSession, on_delete=models.CASCADE, related_name='attendees')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='attendance')
    attendance = models.CharField(max_length=10, choices=Attendance.choices, default=Attendance.INVITED)
    note = models.CharField(max_length=255, blank=True)

    TENANT_LOOKUP = 'session__organization_id'

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['session', 'employee'], name='uniq_session_employee'),
        ]


class AuthorizationTask(models.Model):
    """A task in the 720-009 catalogue (T01…), with the criteria from 720-008."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    code = models.CharField(max_length=10)
    task = models.CharField(max_length=200)
    technical_criteria = models.TextField(blank=True)
    critical_criteria = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['code']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'code'], name='uniq_authorization_task_code'),
        ]

    def __str__(self):
        return f'{self.code} {self.task}'


class TaskAuthorization(models.Model):
    """
    One row of the Authorization Register (GPS-HRF-720-009): an employee and a task scope,
    the 720-007 assessment, HSE verification and the Operations decision. A decided row is
    never edited; a new decision supersedes it and the old row is kept.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='authorizations')
    task = models.ForeignKey(AuthorizationTask, on_delete=models.PROTECT, related_name='authorizations')
    scope = models.CharField(max_length=255, help_text='Scope / model / limits')
    assessment_ref = models.CharField(max_length=60, blank=True)
    assessment_date = models.DateField(null=True, blank=True)
    assessor = models.CharField(max_length=150, blank=True)
    rating = models.CharField(max_length=2, choices=Rating.choices, blank=True)
    critical_result = models.CharField(max_length=10, choices=CriticalResult.choices, blank=True)
    hse_verification = models.CharField(max_length=10, choices=Verification.choices, blank=True)
    hse_reviewer = models.CharField(max_length=150, blank=True)
    hse_date = models.DateField(null=True, blank=True)
    decision = models.CharField(max_length=20, choices=Decision.choices, default=Decision.PENDING)
    approver = models.CharField(max_length=150, blank=True, help_text='Operations approver')
    authorization_date = models.DateField(null=True, blank=True)
    authorization_ref = models.CharField(max_length=60, blank=True)
    reassessment_due = models.DateField(null=True, blank=True, help_text='Risk-based reassessment due')
    annual_review_due = models.DateField(null=True, blank=True)
    credential_expiry = models.DateField(null=True, blank=True)
    evidence_ref = models.CharField(max_length=255, blank=True)
    file = models.FileField(upload_to=authorization_upload_path, max_length=255, blank=True)
    file_name = models.CharField(max_length=255, blank=True)
    restrictions = models.TextField(blank=True, help_text='Supervision / restrictions')
    is_superseded = models.BooleanField(default=False)
    superseded_by = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['employee__employee_id', 'task__code', '-created_at']


class AuthorizationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    authorization = models.ForeignKey(TaskAuthorization, on_delete=models.CASCADE, related_name='events')
    kind = models.CharField(max_length=20)
    summary = models.TextField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
