import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.context.models import RegisterEntry
from .constants import (
    SCORES, Assessment, Layout, Result, Rule, Source, StepStatus, Unit, YearStatus,
)

USER = settings.AUTH_USER_MODEL


class ObjectiveYear(models.Model):
    """One year's objectives register: its document control, approval and closure."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='objective_years')
    year = models.PositiveSmallIntegerField()
    layout = models.CharField(max_length=10, choices=Layout.choices, default=Layout.REGISTER)
    document_number = models.CharField(max_length=40, blank=True)
    revision = models.CharField(max_length=40, blank=True)
    prepared_by = models.CharField(max_length=255, blank=True)
    checked_by = models.CharField(max_length=255, blank=True)
    approver = models.CharField(max_length=255, blank=True)
    reporting_note = models.CharField(max_length=255, blank=True, help_text='e.g. reporting cut-off')
    status = models.CharField(max_length=10, choices=YearStatus.choices, default=YearStatus.PROPOSED)
    # Top management's decision, recorded by HSE with its evidence.
    approved_by_name = models.CharField(max_length=255, blank=True)
    approved_on = models.DateField(null=True, blank=True)
    approval_evidence = models.TextField(blank=True)
    approval_recorded_by = models.ForeignKey(USER, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    closed_on = models.DateField(null=True, blank=True)
    closure_note = models.TextField(blank=True)
    closed_by = models.ForeignKey(USER, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-year']
        constraints = [models.UniqueConstraint(fields=['organization', 'year'], name='uniq_objective_year')]

    def __str__(self):
        return f'Objectives {self.year}'

    @property
    def scored_quarterly(self) -> bool:
        return self.layout == Layout.REGISTER


class Objective(RegisterEntry):
    """A row of the register. The number is permanent within its year; ref is OBJ-<year>-<nn>."""
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='objectives')
    year = models.ForeignKey(ObjectiveYear, on_delete=models.CASCADE, related_name='objectives')
    number = models.PositiveSmallIntegerField()
    title = models.TextField(help_text='Description of objective')
    short_title = models.CharField(max_length=255, blank=True)
    present_status = models.TextField(blank=True, help_text='Present status / baseline')
    target = models.TextField(blank=True, help_text='Set target')
    time_frame = models.CharField(max_length=255, blank=True)
    derived_from = models.TextField(blank=True)
    legal_refs = models.TextField(blank=True, help_text='Legal and other objectives')
    programme = models.TextField(blank=True, help_text='Planned programme, when it is not listed as steps')
    responsibility = models.CharField(max_length=500, blank=True)
    budget = models.TextField(blank=True, help_text='Budget / resources')
    remark = models.TextField(blank=True)
    criteria = models.TextField(blank=True, help_text='Key performance criteria / evaluation method')
    expected_results = models.TextField(blank=True)
    weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text='Percent')
    overall_target = models.TextField(blank=True)
    evidence_reference = models.TextField(blank=True)
    monitoring_frequency = models.CharField(max_length=255, blank=True)
    smart_assessment = models.TextField(blank=True)
    # Year review ("Management summary").
    assessment = models.CharField(max_length=20, choices=Assessment.choices, blank=True)
    evaluation = models.TextField(blank=True)
    evidence_to_retrieve = models.TextField(blank=True)
    review_owner = models.CharField(max_length=255, blank=True)
    result = models.TextField(blank=True)
    follow_up = models.TextField(blank=True, help_text='What happens next when the objective was not achieved')
    successor = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='predecessors')
    risk_or_opportunity = models.ForeignKey('context.RiskOrOpportunity', on_delete=models.SET_NULL, null=True,
                                            blank=True, related_name='objectives')

    class Meta:
        ordering = ['year__year', 'number']
        constraints = [
            # Deleted rows keep their number, so it is never reused.
            models.UniqueConstraint(fields=['year', 'number'], name='uniq_objective_number'),
        ]

    def __str__(self):
        return f'{self.ref} {self.short_title or self.title}'


class _Part(models.Model):
    """A row under an objective, removed softly."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    number = models.PositiveSmallIntegerField()
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Indicator(_Part):
    """What is measured (the 'Performance monitoring' sheet). Percentages are stored as 95, not 0.95."""
    objective = models.ForeignKey(Objective, on_delete=models.CASCADE, related_name='indicators')
    name = models.CharField(max_length=500)
    target = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    unit = models.CharField(max_length=12, choices=Unit.choices, default=Unit.PERCENT)
    rule = models.CharField(max_length=2, choices=Rule.choices, default=Rule.AT_LEAST)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.MANUAL)
    period_note = models.CharField(max_length=255, blank=True, help_text='e.g. 2026 YTD')
    evidence_source = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    # A context figure such as last year's count: shown as it is labelled, never assessed.
    reference_label = models.CharField(max_length=255, blank=True)
    override = models.CharField(max_length=12, choices=Result.choices, blank=True)
    override_reason = models.TextField(blank=True)

    class Meta:
        ordering = ['number']
        constraints = [models.UniqueConstraint(fields=['objective', 'number'], name='uniq_indicator_number')]


class Measurement(models.Model):
    """An indicator's actual for a period. A missing figure has no row; it is never 0."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    indicator = models.ForeignKey(Indicator, on_delete=models.CASCADE, related_name='measurements')
    period = models.CharField(max_length=3)
    as_of = models.DateField()
    value = models.DecimalField(max_digits=14, decimal_places=4)
    evidence = models.TextField()
    note = models.TextField(blank=True)
    recorded_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-as_of', '-updated_at']
        constraints = [models.UniqueConstraint(fields=['indicator', 'period'], name='uniq_measurement_period')]


class ProgrammeStep(_Part):
    """A planned action of the programme. Completion is kept apart from effectiveness."""
    objective = models.ForeignKey(Objective, on_delete=models.CASCADE, related_name='steps')
    action = models.TextField()
    timing = models.CharField(max_length=255, blank=True)
    due_date = models.DateField(null=True, blank=True)
    responsible = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=StepStatus.choices, default=StepStatus.NOT_STARTED)
    progress = models.TextField(blank=True)
    evidence = models.TextField(blank=True)

    class Meta:
        ordering = ['number']
        constraints = [models.UniqueConstraint(fields=['objective', 'number'], name='uniq_programme_step_number')]


class QuarterScore(models.Model):
    """Q1–Q4 decision on effectiveness, 0–3 by the Score Table."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    objective = models.ForeignKey(Objective, on_delete=models.CASCADE, related_name='scores')
    quarter = models.PositiveSmallIntegerField()
    score = models.PositiveSmallIntegerField(choices=list(SCORES.items()))
    evidence = models.TextField()
    scored_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['quarter']
        constraints = [
            models.UniqueConstraint(fields=['objective', 'quarter'], name='uniq_objective_quarter_score'),
            models.CheckConstraint(check=Q(quarter__gte=1, quarter__lte=4), name='objective_quarter_1_4'),
        ]
