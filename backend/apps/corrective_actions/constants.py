from django.db import models


class CAStatus(models.TextChoices):
    """
    Shared action tracker lifecycle. Completion, HSE verification and the
    effectiveness review are separate steps. The stored value 'implemented' is
    kept from the original workflow (existing rows need no migration); it now
    means "completed, awaiting HSE verification".
    """
    OPEN         = 'open',         'Open'
    IN_PROGRESS  = 'in_progress',  'In Progress'
    IMPLEMENTED  = 'implemented',  'Completed — Awaiting Verification'
    VERIFIED     = 'verified',     'Verified — Awaiting Effectiveness Review'
    CLOSED       = 'closed',       'Closed'
    REOPENED     = 'reopened',     'Reopened'


class Responsibility(models.TextChoices):
    INTERNAL = 'internal', 'Internal (GPS)'
    EXTERNAL = 'external', 'External (client / site owner)'


class EffectivenessRequirement(models.TextChoices):
    REQUIRED       = 'required',       'Effectiveness review required'
    NOT_APPLICABLE = 'not_applicable', 'Effectiveness review not applicable'


class NotificationMethod(models.TextChoices):
    EMAIL   = 'email',   'Email'
    LETTER  = 'letter',  'Letter'
    PHONE   = 'phone',   'Phone call'
    MEETING = 'meeting', 'Meeting / in person'
    OTHER   = 'other',   'Other'


class SiteVerificationOutcome(models.TextChoices):
    CORRECTED     = 'corrected',     'Correction confirmed on site'
    NOT_CORRECTED = 'not_corrected', 'Not corrected'


class CAPriority(models.TextChoices):
    LOW      = 'low',      'Low'
    MEDIUM   = 'medium',   'Medium'
    HIGH     = 'high',     'High'
    CRITICAL = 'critical', 'Critical'


class CAType(models.TextChoices):
    CORRECTIVE  = 'corrective',  'Corrective'
    PREVENTIVE  = 'preventive',  'Preventive'
    IMPROVEMENT = 'improvement', 'Improvement Opportunity'


class CASource(models.TextChoices):
    INVESTIGATION     = 'investigation',      'Investigation'
    INCIDENT          = 'incident',           'Incident'
    AUDIT             = 'audit',              'Audit Finding'
    RISK_ASSESSMENT   = 'risk_assessment',    'HIRA'
    LEGAL_EVALUATION  = 'legal_evaluation',   'Legal Compliance Evaluation'
    OBJECTIVE         = 'objective',          'Objective Programme'
    ISSUE             = 'issue',              'Issue (from potential incidents)'
    CONTEXT_RISK      = 'context_risk',       'Risk & opportunity register'
    MANAGEMENT_REVIEW = 'management_review',  'Management Review'
    OTHER             = 'other',              'Other'


# The link field each source type must carry. Types without an entry have no
# record to link to yet (management review, other). Future modules (meetings,
# drills, training) add their own choice and link field here.
SOURCE_LINK_FIELDS: dict[str, str] = {
    CASource.INVESTIGATION:    'source_investigation',
    CASource.INCIDENT:         'source_incident',
    CASource.AUDIT:            'source_audit_finding',
    CASource.RISK_ASSESSMENT:  'source_risk_assessment',
    CASource.LEGAL_EVALUATION: 'source_legal_review',
    CASource.OBJECTIVE:        'source_objective',
    CASource.ISSUE:            'source_issue',
    CASource.CONTEXT_RISK:     'source_context_risk',
}


class EffectivenessRating(models.TextChoices):
    FULLY_EFFECTIVE    = 'fully_effective',    'Fully Effective'
    PARTIALLY_EFFECTIVE = 'partially_effective', 'Partially Effective'
    NOT_EFFECTIVE      = 'not_effective',      'Not Effective'


# Valid status transitions: { current_status: [allowed_next_statuses] }
VALID_STATUS_TRANSITIONS: dict[str, list[str]] = {
    CAStatus.OPEN:        [CAStatus.IN_PROGRESS],
    CAStatus.IN_PROGRESS: [CAStatus.IMPLEMENTED],
    CAStatus.IMPLEMENTED: [CAStatus.VERIFIED, CAStatus.IN_PROGRESS],
    CAStatus.VERIFIED:    [CAStatus.CLOSED, CAStatus.IN_PROGRESS],
    CAStatus.CLOSED:      [CAStatus.REOPENED],
    CAStatus.REOPENED:    [CAStatus.IN_PROGRESS],
}

# Capability required to move a CA INTO each status. None: the people working
# the action (assignee, creator, GPS follow-up owner) may, as may ohs.manage.
# Sending completed or verified work back to In Progress needs ohs.manage
# (enforced in the service).
TRANSITION_REQUIRED_CAPABILITY: dict[str, str | None] = {
    CAStatus.IN_PROGRESS: None,
    CAStatus.IMPLEMENTED: None,
    CAStatus.VERIFIED: 'ohs.manage',
    CAStatus.CLOSED: 'ohs.manage',
    CAStatus.REOPENED: 'ohs.manage',
}

OPEN_STATUSES = [CAStatus.OPEN, CAStatus.IN_PROGRESS, CAStatus.IMPLEMENTED, CAStatus.VERIFIED, CAStatus.REOPENED]
