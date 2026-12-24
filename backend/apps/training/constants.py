"""
Competence, training and awareness (ISO 45001 clause 7.2/7.3), following
GPS-HSP-720.
"""
from django.db import models


class Category(models.TextChoices):
    GENERAL     = 'general',     'General'
    OPERATIONAL = 'operational', 'Operational'
    TECHNICAL   = 'technical',   'Technical'
    MANAGEMENT  = 'management',  'Management'
    RESERVED    = 'reserved',    'Reserved'


class Level(models.TextChoices):
    """Role matrix codes (GPS-HRF-720-004, HSP-720 Rev 01 §4). Not applicable is no row."""
    MANDATORY   = 'M', 'Mandatory'
    CONDITIONAL = 'C', 'Conditional'
    AWARENESS   = 'A', 'Awareness'


class RosterStatus(models.TextChoices):
    ACTIVE   = 'active',   'Active'
    INACTIVE = 'inactive', 'Inactive'


class CompetenceState(models.TextChoices):
    """HSP-720 §4 states. Attendance alone never moves a record to verified."""
    NOT_ASSESSED = 'not_assessed', 'Not assessed'
    GAP          = 'gap',          'Gap identified'
    SUPERVISED   = 'supervised',   'Development under supervision'
    VERIFIED     = 'verified',     'Competence verified'


class AssessmentMethod(models.TextChoices):
    WRITTEN     = 'written',     'Written or oral questions'
    PRACTICAL   = 'practical',   'Practical demonstration'
    OBSERVATION = 'observation', 'Workplace observation'
    RECOGNITION = 'recognition', 'Existing qualification or evidence recognised'


class SessionStatus(models.TextChoices):
    """The workbook's plan statuses (Plan Register), plus cancelled."""
    NOT_SCHEDULED = 'not_scheduled', 'Not scheduled'
    PLANNED       = 'planned',       'Planned'
    IN_PROGRESS   = 'in_progress',   'In progress'
    HELD          = 'held',          'Completed'
    DEFERRED      = 'deferred',      'Deferred'
    CANCELLED     = 'cancelled',     'Cancelled'


OPEN_SESSION_STATUSES = (SessionStatus.NOT_SCHEDULED, SessionStatus.PLANNED, SessionStatus.IN_PROGRESS,
                         SessionStatus.DEFERRED)


class Attendance(models.TextChoices):
    INVITED  = 'invited',  'Invited'
    ATTENDED = 'attended', 'Attended'
    ABSENT   = 'absent',   'Absent'


class Effectiveness(models.TextChoices):
    PENDING       = 'pending',       'Evaluation pending'
    EFFECTIVE     = 'effective',     'Effective'
    NOT_EFFECTIVE = 'not_effective', 'Not effective'


class EventKind(models.TextChoices):
    COMPLETION    = 'completion',    'Training or evidence recorded'
    ASSESSMENT    = 'assessment',    'Assessment recorded'
    IMPORTED      = 'imported',      'Imported from the workbook'
    RESTRICTION   = 'restriction',   'Restrictions changed'
    APPLICABILITY = 'applicability', 'Applicability changed'


# Cell status in the matrix (symbols and words, never colour alone).
class CellStatus(models.TextChoices):
    NOT_REQUIRED   = 'not_required',   'Not required'
    NOT_APPLICABLE = 'not_applicable', 'N/A'
    CONDITIONAL    = 'conditional',    'Conditional: assign or N/A'
    NOT_ASSESSED   = 'not_assessed',   'Not assessed'
    GAP            = 'gap',            'Gap'
    EXPIRED        = 'expired',        'Expired'
    CLOSED         = 'closed',         'Closed'


# ── Task authorization (GPS-HRF-720-009, assessed on 720-007 against 720-008) ─────

class Decision(models.TextChoices):
    """Operations' decision on independent work (HSP-720 §8)."""
    AUTHORIZED = 'Authorized',      'Authorized'
    SUPERVISED = 'Supervised only', 'Supervised only'
    RESTRICTED = 'Restricted',      'Restricted'


class AuthorizationStatus(models.TextChoices):
    """Computed, never stored."""
    AUTHORIZED     = 'Authorized',      'Authorized'
    SUPERVISED     = 'Supervised only', 'Supervised only'
    RESTRICTED     = 'Restricted',      'Restricted'
    REVIEW_OVERDUE = 'Review overdue',  'Review overdue'
    SUPERSEDED     = 'Superseded',      'Superseded'


EXPIRING_SOON_DAYS = 60
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
EVIDENCE_MIME_TYPES = {'application/pdf', 'image/jpeg', 'image/png', 'image/heic', 'image/heif', 'image/webp'}
