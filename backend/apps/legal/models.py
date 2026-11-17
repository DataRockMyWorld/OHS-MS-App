"""
The GPS legal and other requirements register (GPS-HSP-613).

LegalSource is one instrument (LAW01 …: Act, regulation, L.I.); Requirement is
one obligation drawn from it (GPS-LR-001 …) or one other requirement (OR-001 …:
client rules, company policy, ISO 45001). Compliance is concluded by dated
evaluations, kept as a history: the requirement shows the latest one. Renewals
track certificates and licences per asset; decisions record applicability
rulings. Every change writes a ContextEvent (register 'legal').
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.context.models import RegisterEntry
from .constants import Applicability, ComplianceStatus, Kind, Priority, ReviewKind


class LegalSource(models.Model):
    """A legal instrument, kept even when superseded (its history matters)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='legal_sources')
    code = models.CharField(max_length=20, help_text='Source ID, e.g. LAW17')
    title = models.CharField(max_length=255, help_text='Legislation / instrument')
    citation = models.CharField(max_length=100, blank=True)
    topic = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=255, blank=True, help_text='Source status, e.g. Current; Repealed / superseded')
    note = models.TextField(blank=True, help_text='Research / applicability note')
    legacy_location = models.CharField(max_length=255, blank=True)
    url = models.URLField(max_length=500, blank=True, help_text='Public source URL (official text preferred)')
    verification = models.CharField(max_length=50, blank=True, help_text='Reviewed / Verify / Conditional / Superseded')
    checked_on = models.DateField(null=True, blank=True, help_text='When the source was last checked (HSP-613)')
    superseded_by = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='supersedes')
    position = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['position', 'code']
        constraints = [models.UniqueConstraint(fields=['organization', 'code'], condition=Q(is_deleted=False),
                                               name='uniq_legal_source_code')]

    def __str__(self):
        return f'{self.code} {self.title}'


class Requirement(RegisterEntry):
    """One obligation (legal) or other requirement. review_due is the workbook's 'Next review / due'."""
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='legal_requirements')
    kind = models.CharField(max_length=5, choices=Kind.choices, default=Kind.LEGAL)
    position = models.PositiveIntegerField(default=0)
    source = models.ForeignKey(LegalSource, on_delete=models.PROTECT, null=True, blank=True,
                               related_name='requirements', help_text='Instrument (legal obligations)')
    party = models.CharField(max_length=255, blank=True, help_text='Source / party (other requirements)')
    source_type = models.CharField(max_length=100, blank=True, help_text='Client HSE, company policy … (other)')
    theme = models.CharField(max_length=255, blank=True)
    clause = models.CharField(max_length=255, blank=True, help_text="Exact section / clause; blank = not yet verified")
    requirement = models.TextField(help_text='GPS-facing obligation / assessment question, or the requirement')
    trigger = models.TextField(blank=True, help_text='Trigger / scope condition, or when it applies')
    sites = models.CharField(max_length=255, blank=True, help_text='Site / operation')
    accountable = models.CharField(max_length=255, blank=True, help_text='Accountable owner (function)')
    supporting = models.CharField(max_length=255, blank=True, help_text='Supporting / applicable functions')
    proposed_applicability = models.CharField(max_length=15, choices=Applicability.choices, blank=True)
    applicability = models.CharField(max_length=15, choices=Applicability.choices, default=Applicability.TO_VALIDATE)
    applicability_reason = models.TextField(blank=True, help_text='Justification / legal interpretation')
    required_evidence = models.TextField(blank=True)
    cadence = models.CharField(max_length=255, blank=True, help_text='Evaluation cadence')
    regulator = models.CharField(max_length=255, blank=True)
    document_version = models.CharField(max_length=255, blank=True, help_text='Document / clause version (other)')
    priority = models.CharField(max_length=15, choices=Priority.choices, default=Priority.TO_PRIORITISE)
    caution = models.TextField(blank=True, help_text='Legal validation / caution')
    source_url = models.CharField(max_length=500, blank=True, help_text='Source URL or record location')
    action_refs = models.CharField(max_length=255, blank=True, help_text='Gap / corrective action ID(s)')
    # The latest evaluation's conclusion, kept on the row for sorting and filtering; set only by evaluations.
    status = models.CharField(max_length=20, choices=ComplianceStatus.choices, default=ComplianceStatus.NOT_ASSESSED)
    last_assessed = models.DateField(null=True, blank=True)
    evidence_reference = models.TextField(blank=True)
    evidence_verified_by = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['kind', 'position']
        constraints = [models.UniqueConstraint(fields=['organization', 'ref'], condition=Q(is_deleted=False),
                                               name='uniq_legal_requirement_ref')]

    def __str__(self):
        return f'{self.ref} {self.requirement[:60]}'

    # Used by the action tracker's source link.
    @property
    def title(self) -> str:
        return f'{self.ref} {(self.theme or self.requirement)[:120]}'

    @property
    def reference_number(self) -> str:
        return self.ref


class Evaluation(models.Model):
    """One compliance evaluation of one requirement (HSP-613 §evaluate). Never edited: later results add a row."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    number = models.CharField(max_length=20, help_text='CE-2026-0001')
    requirement = models.ForeignKey(Requirement, on_delete=models.CASCADE, related_name='evaluations')
    status = models.CharField(max_length=20, choices=ComplianceStatus.choices)
    evaluated_on = models.DateField()
    evaluator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    evaluator_name = models.CharField(max_length=255, blank=True, help_text='As recorded in an imported workbook')
    evidence_examined = models.TextField(blank=True)
    coverage = models.TextField(blank=True, help_text='Sample and locations covered; limits of the sample')
    finding = models.TextField(blank=True)
    improvement = models.TextField(blank=True, help_text='Opportunity for improvement (never replaces Noncompliant)')
    evidence_reference = models.TextField(blank=True)
    next_review = models.DateField(null=True, blank=True)
    from_import = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-evaluated_on', '-created_at']
        constraints = [models.UniqueConstraint(fields=['organization', 'number'], name='uniq_legal_evaluation_number')]


class Renewal(models.Model):
    """A certificate, licence, insurance or permit with an expiry, per asset or premises (workbook sheet 06)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='legal_renewals')
    ref = models.CharField(max_length=20, help_text='REN-001')
    requirement = models.ForeignKey(Requirement, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='renewals')
    document_type = models.CharField(max_length=255, help_text='Document / approval type')
    holder = models.CharField(max_length=255, blank=True, help_text='GPS legal holder / responsible party')
    asset = models.CharField(max_length=255, blank=True, help_text='Asset / premises / vehicle')
    required = models.CharField(max_length=255, blank=True, help_text='Required? (To validate, Yes, Conditional …)')
    number = models.CharField(max_length=100, blank=True, help_text='Certificate / licence no.')
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    internal_review_by = models.DateField(null=True, blank=True)
    accountable = models.CharField(max_length=255, blank=True)
    evidence_location = models.TextField(blank=True)
    action_refs = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['position', 'ref']
        constraints = [models.UniqueConstraint(fields=['organization', 'ref'], condition=Q(is_deleted=False),
                                               name='uniq_legal_renewal_ref')]


class Decision(models.Model):
    """An applicability ruling on one or more requirements (workbook sheet 08)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='legal_decisions')
    ref = models.CharField(max_length=20, help_text='APR-001')
    requirements = models.ManyToManyField(Requirement, blank=True, related_name='decisions')
    requirement_refs = models.CharField(max_length=255, blank=True, help_text='Obligation IDs as written')
    question = models.TextField()
    evidence_required = models.TextField(blank=True, help_text='Evidence or legal opinion required')
    proposed = models.TextField(blank=True, help_text='Proposed classification')
    outcome = models.TextField(blank=True, help_text='Validated outcome')
    reviewer = models.CharField(max_length=255, blank=True, help_text='Responsible reviewer')
    decided_on = models.DateField(null=True, blank=True)
    reference = models.TextField(blank=True, help_text='Reference / evidence')
    follow_up = models.TextField(blank=True, help_text='Change impact / follow-up')
    position = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        ordering = ['position', 'ref']
        constraints = [models.UniqueConstraint(fields=['organization', 'ref'], condition=Q(is_deleted=False),
                                               name='uniq_legal_decision_ref')]


class LegalReview(models.Model):
    """The quarterly change/action check and the six-monthly formal evaluation round (HSP-613)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='legal_reviews')
    kind = models.CharField(max_length=10, choices=ReviewKind.choices)
    held_on = models.DateField()
    participants = models.TextField()
    changes_found = models.TextField(blank=True, help_text='New or changed requirements; "none found" is recorded too')
    outcome = models.TextField(blank=True)
    next_due = models.DateField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-held_on', '-created_at']


class AiRequest(models.Model):
    """
    A question or update text sent to the AI assistant, and what came back. AI
    suggestions are proposals: nothing changes until HSE accepts an item.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('core.Organization', on_delete=models.CASCADE, related_name='+')
    kind = models.CharField(max_length=10, choices=[('ask', 'Question'), ('update', 'Proposed update')])
    prompt = models.TextField()
    source_note = models.CharField(max_length=500, blank=True, help_text='Where the update text comes from')
    # Answered by a Celery task (the call can take longer than a web request should); the page polls.
    status = models.CharField(max_length=10, default='pending',
                              choices=[('pending', 'Working'), ('done', 'Done'), ('failed', 'Failed')])
    error = models.TextField(blank=True)
    result = models.JSONField(default=dict)
    applied = models.JSONField(default=list, help_text='Indexes of accepted suggestions')
    model = models.CharField(max_length=50, blank=True)
    request_id = models.CharField(max_length=100, blank=True)
    asked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
