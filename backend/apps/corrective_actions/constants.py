from django.db import models


class CAStatus(models.TextChoices):
    OPEN         = 'open',         'Open'
    IN_PROGRESS  = 'in_progress',  'In Progress'
    IMPLEMENTED  = 'implemented',  'Implemented — Awaiting Review'
    CLOSED       = 'closed',       'Closed'
    REOPENED     = 'reopened',     'Reopened'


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
    AUDIT             = 'audit',              'Audit'
    RISK_ASSESSMENT   = 'risk_assessment',    'Risk Assessment'
    MANAGEMENT_REVIEW = 'management_review',  'Management Review'
    OTHER             = 'other',              'Other'


class EffectivenessRating(models.TextChoices):
    FULLY_EFFECTIVE    = 'fully_effective',    'Fully Effective'
    PARTIALLY_EFFECTIVE = 'partially_effective', 'Partially Effective'
    NOT_EFFECTIVE      = 'not_effective',      'Not Effective'


# Valid status transitions: { current_status: [allowed_next_statuses] }
VALID_STATUS_TRANSITIONS: dict[str, list[str]] = {
    CAStatus.OPEN:        [CAStatus.IN_PROGRESS],
    CAStatus.IN_PROGRESS: [CAStatus.IMPLEMENTED],
    CAStatus.IMPLEMENTED: [CAStatus.CLOSED, CAStatus.IN_PROGRESS],
    CAStatus.CLOSED:      [CAStatus.REOPENED],
    CAStatus.REOPENED:    [CAStatus.IN_PROGRESS],
}

# Capability required to move a CA INTO each status. None: the assignee or
# creator may (object permission), as may anyone with ohs.manage.
TRANSITION_REQUIRED_CAPABILITY: dict[str, str | None] = {
    CAStatus.IN_PROGRESS: None,
    CAStatus.IMPLEMENTED: None,
    CAStatus.CLOSED: 'ohs.manage',
    CAStatus.REOPENED: 'ohs.manage',
}
