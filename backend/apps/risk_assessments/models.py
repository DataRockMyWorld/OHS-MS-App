"""
The GPS HIRA register (GPS-HSP-612).

HazardAssessment is one assessment area (a workbook sheet: Head Office,
Pre-work, Field Work); Hazard is one row. The workbook's "Ref (source)" is a
location/activity code shared by several rows, so each hazard also has its own
permanent entry ID (HO-001 …). Missing scores mean "not scored", never zero.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.context.models import RegisterEntry
from .constants import Acceptance


class HazardAssessment(models.Model):
    """An assessment area: the location or activity group a workbook sheet covers."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='hazard_assessments')
    code = models.CharField(max_length=8, help_text='Prefix of the entry IDs, e.g. HO')
    title = models.CharField(max_length=255)
    note = models.TextField(blank=True, help_text='The sheet note, e.g. how ratings are to be read')
    position = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['position', 'title']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'code'], condition=Q(is_deleted=False),
                                    name='uniq_hira_assessment_code'),
        ]

    def __str__(self):
        return f'{self.code} {self.title}'


class Hazard(RegisterEntry):
    """One HIRA row: hazard, event, causes, consequences, initial rating, controls, residual rating."""
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='hazards')
    assessment = models.ForeignKey(HazardAssessment, on_delete=models.PROTECT, related_name='hazards')
    position = models.PositiveIntegerField(default=0, help_text='Row order within the assessment, as in the workbook')
    source_ref = models.CharField(max_length=30, blank=True, help_text='Ref (source): the location/activity code')
    activity = models.TextField(blank=True, help_text='Location / activity')
    hazard = models.TextField()
    hazardous_event = models.TextField(blank=True)
    causes = models.TextField(blank=True)
    consequences = models.TextField(blank=True, help_text='Human injury or ill-health consequences')
    persons_exposed = models.TextField(blank=True)
    initial_probability = models.PositiveSmallIntegerField(null=True, blank=True)
    initial_effect = models.PositiveSmallIntegerField(null=True, blank=True)
    preventive_controls = models.TextField(blank=True)
    protective_controls = models.TextField(blank=True)
    residual_probability = models.PositiveSmallIntegerField(null=True, blank=True)
    residual_effect = models.PositiveSmallIntegerField(null=True, blank=True)
    severity_basis = models.TextField(blank=True, help_text='Why the residual effect is lower than the initial effect')
    further_controls = models.TextField(blank=True, help_text='Further controls / action')
    responsible_function = models.CharField(max_length=255, blank=True)
    review_status = models.TextField(blank=True)
    # Residual ratings stay indicative until the existing controls are verified (HSP-612 §6).
    controls_verified_on = models.DateField(null=True, blank=True)
    controls_verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                             blank=True, related_name='+')
    verification_evidence = models.TextField(blank=True)
    acceptance = models.CharField(max_length=14, choices=Acceptance.choices, blank=True)
    acceptance_note = models.TextField(blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='+')
    accepted_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['assessment__position', 'position']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'ref'], condition=Q(is_deleted=False),
                                    name='uniq_hazard_ref'),
        ]

    def __str__(self):
        return f'{self.ref} {self.hazard[:60]}'

    # Used by the action tracker's source link.
    @property
    def title(self) -> str:
        return f'{self.ref} {self.hazard[:120]}'

    @property
    def reference_number(self) -> str:
        return self.ref


class HiraReview(models.Model):
    """The six-monthly formal review of the HIRA (HSP-612 §10)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='hira_reviews')
    held_on = models.DateField()
    reviewers = models.TextField()
    worker_input = models.TextField(blank=True)
    outcome = models.TextField(blank=True)
    next_review_due = models.DateField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-held_on']
