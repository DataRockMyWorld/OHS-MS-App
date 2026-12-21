"""
Context of the organization (GPS-HSP-400) and system risks and opportunities (GPS-HSP-610).

Each register row is one model row with a permanent ref (INT-04, IP-E-07, …).
The workbook columns are kept as they are; the fields HSP-400 adds (source or
evidence, owner, monitoring method, review date …) sit beside them and may be
blank after an import until HSE completes them. Ratings and bands are never
stored: they are looked up in the organization's matrix when shown.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from .constants import (
    ControlStatus, EngagementPriority, Effectiveness, EntryStatus, EventKind, ImportStatus, OpportunityDecision,
    OpportunityPriority, Register, Scope, Swot,
)


def import_upload_path(instance, filename):
    return f'organizations/{instance.organization_id}/context/imports/{instance.id}/{filename}'


class ManagementSystemScope(models.Model):
    """
    ISO 45001 Clause 4.3 — scope of the OH&S management system. One per
    organization. The Managing Director approves changes (HSP-400 §9).
    """
    organization = models.OneToOneField('core.Organization', on_delete=models.CASCADE, related_name='ohsms_scope')
    scope_statement = models.TextField(help_text='Formal statement of what the OH&S management system covers.')
    boundaries_and_applicability = models.TextField(blank=True)
    activities_products_services = models.TextField(blank=True)
    exclusions = models.TextField(blank=True)
    approved_on = models.DateField(null=True, blank=True)
    approved_by_name = models.CharField(max_length=255, blank=True, help_text='Normally the Managing Director')
    approval_reference = models.CharField(max_length=255, blank=True,
                                          help_text='Minutes, signed copy or document revision')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='scope_updates')
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Management System Scope'

    def __str__(self):
        return f'Scope — {self.organization.name}'


class RegisterEntry(models.Model):
    """Fields every register row shares: ref, HSP-400 ownership and review, soft delete."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ref = models.CharField(max_length=20)
    # HSP-400 §5 / §7: who owns it, how it is monitored, when it is next reviewed.
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='+')
    monitoring_method = models.TextField(blank=True)
    review_due = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')

    class Meta:
        abstract = True


class ContextIssue(RegisterEntry):
    """A row of GPS-OHS-410-001 (clause 4.1)."""
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='context_issues')
    scope = models.CharField(max_length=10, choices=Scope.choices)
    swot = models.CharField(max_length=12, choices=Swot.choices, blank=True)
    recorded_on = models.DateField(null=True, blank=True)
    description = models.TextField(help_text='The actual condition (the issue)')
    effect_on_ohsms = models.TextField(blank=True)
    action = models.TextField(blank=True)
    expected_result = models.TextField(blank=True, help_text='Expected result / effectiveness evidence')
    status = models.CharField(max_length=6, choices=EntryStatus.choices, default=EntryStatus.OPEN)
    lead_department = models.ForeignKey('core.Department', on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name='+')
    supporting_departments = models.ManyToManyField('core.Department', blank=True, related_name='+')
    responsibility_note = models.CharField(max_length=500, blank=True,
                                           help_text='Responsible names not matched to a department')
    # HSP-400 §5
    source_evidence = models.TextField(blank=True)
    affected_process = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['scope', 'ref']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'ref'], condition=Q(is_deleted=False),
                                    name='uniq_context_issue_ref'),
        ]

    def __str__(self):
        return f'{self.ref} {self.description[:60]}'


class InterestedParty(RegisterEntry):
    """A row of GPS-OHS-420-001 (clause 4.2)."""
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='interested_parties')
    scope = models.CharField(max_length=10, choices=Scope.choices)
    name = models.CharField(max_length=500)
    needs_expectations = models.TextField(blank=True)
    related_issues = models.TextField(blank=True, help_text='Issues related to the needs and expectations')
    risk_or_opportunity = models.TextField(blank=True, help_text='Possible OH&S risk or opportunity')
    legal_requirements = models.TextField(blank=True, help_text='Legal requirements (to verify)')
    legal_verified = models.BooleanField(default=False)
    other_requirements = models.TextField(blank=True, help_text='Other requirements / commitments')
    priority = models.CharField(max_length=16, choices=EngagementPriority.choices, blank=True)
    # HSP-400 §7
    source = models.TextField(blank=True, help_text='Where the need was confirmed (the party, an authority …)')
    applicability = models.TextField(blank=True)
    disposition = models.TextField(blank=True, help_text='What GPS decided to do about it')

    class Meta:
        ordering = ['scope', 'ref']
        verbose_name_plural = 'interested parties'
        constraints = [
            models.UniqueConstraint(fields=['organization', 'ref'], condition=Q(is_deleted=False),
                                    name='uniq_interested_party_ref'),
        ]

    def __str__(self):
        return f'{self.ref} {self.name[:60]}'


class RiskOrOpportunity(RegisterEntry):
    """
    A row of GPS-OHS-610-001 (clause 6.1): the risk and/or opportunity arising
    from one issue or interested party. The ref is the source's ref; entries
    without a source take RO-nn.
    """
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE,
                                     related_name='risks_and_opportunities')
    source_issue = models.ForeignKey(ContextIssue, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='risks')
    source_party = models.ForeignKey(InterestedParty, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='risks')
    risk = models.TextField(blank=True)
    probability = models.PositiveSmallIntegerField(null=True, blank=True)
    effect = models.PositiveSmallIntegerField(null=True, blank=True)
    risk_actions = models.TextField(blank=True)
    # A forecast, not a verified residual rating (HSP-610 §7).
    predicted_probability = models.PositiveSmallIntegerField(null=True, blank=True)
    predicted_effect = models.PositiveSmallIntegerField(null=True, blank=True)
    opportunity = models.TextField(blank=True)
    opportunity_actions = models.TextField(blank=True)
    opportunity_priority = models.CharField(max_length=6, choices=OpportunityPriority.choices, blank=True)
    opportunity_decision = models.CharField(max_length=8, choices=OpportunityDecision.choices, blank=True)
    decision_reason = models.TextField(blank=True)
    lead_department = models.ForeignKey('core.Department', on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name='+')
    supporting_departments = models.ManyToManyField('core.Department', blank=True, related_name='+')
    responsibility_note = models.CharField(max_length=500, blank=True)
    last_reviewed = models.DateField(null=True, blank=True)
    comments = models.TextField(blank=True)
    performance_criteria = models.TextField(blank=True, help_text='Key performance criteria')
    expected_results = models.TextField(blank=True)
    evidence_reference = models.TextField(blank=True, help_text='Referenced documented evidence of review')
    ineffectiveness_action = models.TextField(blank=True, help_text='Required action for ineffectiveness')
    # Verified residual: only after implementation evidence and effectiveness are checked.
    residual_probability = models.PositiveSmallIntegerField(null=True, blank=True)
    residual_effect = models.PositiveSmallIntegerField(null=True, blank=True)
    residual_assessed_on = models.DateField(null=True, blank=True)
    residual_assessed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                             blank=True, related_name='+')
    residual_basis = models.TextField(blank=True)
    status = models.CharField(max_length=6, choices=EntryStatus.choices, default=EntryStatus.OPEN)

    class Meta:
        ordering = ['ref']
        verbose_name_plural = 'risks and opportunities'
        constraints = [
            models.UniqueConstraint(fields=['organization', 'ref'], condition=Q(is_deleted=False),
                                    name='uniq_risk_opportunity_ref'),
            models.UniqueConstraint(fields=['source_issue'], condition=Q(is_deleted=False),
                                    name='uniq_risk_per_issue'),
            models.UniqueConstraint(fields=['source_party'], condition=Q(is_deleted=False),
                                    name='uniq_risk_per_party'),
        ]

    def __str__(self):
        return self.title

    # Used by objectives (the linked risk or opportunity).
    @property
    def title(self) -> str:
        return f'{self.ref} {(self.risk or self.opportunity)[:120]}'.strip()

    @property
    def type(self) -> str:
        return 'risk' if self.risk.strip() else 'opportunity'


class QuarterlyReview(models.Model):
    """Q1–Q4 evaluation of an entry's actions for effectiveness (610 columns S–V)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    entry = models.ForeignKey(RiskOrOpportunity, on_delete=models.CASCADE, related_name='quarterly_reviews')
    year = models.PositiveSmallIntegerField()
    quarter = models.PositiveSmallIntegerField()
    rating = models.CharField(max_length=20, choices=Effectiveness.choices)
    evidence = models.TextField(blank=True)
    reviewed_on = models.DateField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-year', '-quarter']
        constraints = [
            models.UniqueConstraint(fields=['entry', 'year', 'quarter'], name='uniq_quarterly_review'),
        ]


class RiskBand(models.Model):
    """A band of the organization's matrix (e.g. Acceptable / Medium / High)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='risk_bands')
    code = models.CharField(max_length=20)
    label = models.CharField(max_length=40)
    tone = models.CharField(max_length=10, help_text='low, medium or high (display colour)')
    guidance = models.TextField(blank=True)
    rank = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ['rank']
        constraints = [models.UniqueConstraint(fields=['organization', 'code'], name='uniq_risk_band')]


class MatrixCell(models.Model):
    """The band of one probability × effect cell. The band comes from the cell, never from a score threshold."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    probability = models.PositiveSmallIntegerField()
    effect = models.PositiveSmallIntegerField()
    band = models.ForeignKey(RiskBand, on_delete=models.PROTECT, related_name='cells')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['organization', 'probability', 'effect'], name='uniq_matrix_cell'),
        ]


class ContextReview(models.Model):
    """The annual context review (HSP-400 §5, §6.1, §10), including the climate relevance decision."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='context_reviews')
    held_on = models.DateField()
    participants = models.TextField()
    worker_input = models.TextField(help_text='How workers contributed and what they raised')
    outcomes = models.TextField(blank=True)
    climate_relevant = models.BooleanField(null=True, blank=True)
    climate_reasons = models.TextField(blank=True)
    climate_evidence = models.TextField(blank=True)
    next_review_due = models.DateField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-held_on']


class RegisterControl(models.Model):
    """
    Document control of one register (cover page of GPS-HSF-410/420/610): number, revision
    and who prepared, checked and approved it. Read from the workbook cover on import;
    HSE completes what the cover leaves out (e.g. the approval date).
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    register = models.CharField(max_length=10, choices=Register.choices)
    document_number = models.CharField(max_length=40)
    revision = models.CharField(max_length=10, blank=True)
    revision_date = models.DateField(null=True, blank=True)
    revision_reason = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=ControlStatus.choices, default=ControlStatus.DRAFT)
    prepared_by = models.CharField(max_length=120, blank=True)
    prepared_function = models.CharField(max_length=120, blank=True)
    checked_by = models.CharField(max_length=120, blank=True)
    checked_function = models.CharField(max_length=120, blank=True)
    approved_by_name = models.CharField(max_length=120, blank=True)
    approver_function = models.CharField(max_length=120, blank=True)
    approved_on = models.DateField(null=True, blank=True)
    approval_note = models.CharField(max_length=500, blank=True,
                                     help_text='e.g. the cover says the approval date was not recorded')
    revisions = models.JSONField(default=list, blank=True, help_text='Revision table from the cover, oldest first')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['organization', 'register'], name='uniq_register_control')]


class ImportBatch(models.Model):
    """An uploaded register workbook: previewed first, applied only on confirmation. The file is kept."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    register = models.CharField(max_length=10, choices=Register.choices)
    file = models.FileField(upload_to=import_upload_path, max_length=255)
    file_name = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64)
    document_number = models.CharField(max_length=40, blank=True)
    revision = models.CharField(max_length=40, blank=True)
    rows = models.JSONField(help_text='Parsed rows, as read from the file')
    preview = models.JSONField(help_text='Planned changes at preview time')
    status = models.CharField(max_length=10, choices=ImportStatus.choices, default=ImportStatus.PREVIEWED)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    applied_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    applied_at = models.DateTimeField(null=True, blank=True)
    result = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']


class ContextEvent(models.Model):
    """History of every register change, including which import made it."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    register = models.CharField(max_length=10, choices=Register.choices)
    entry_id = models.UUIDField()
    ref = models.CharField(max_length=20)
    kind = models.CharField(max_length=10, choices=EventKind.choices)
    changes = models.JSONField(default=dict, blank=True, help_text='{field: [before, after]}')
    note = models.TextField(blank=True)
    import_batch = models.ForeignKey(ImportBatch, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['entry_id', 'created_at'])]
