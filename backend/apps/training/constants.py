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

class Rating(models.TextChoices):
    NOT_COMPETENT = '0',  '0 — not competent'
    SUPERVISED    = '1',  '1 — supervised'
    INDEPENDENT   = '2',  '2 — independent'
    ADVANCED      = '3',  '3 — advanced'
    NA            = 'NA', 'NA — not applicable'
    NE            = 'NE', 'NE — not evaluated'


class CriticalResult(models.TextChoices):
    PASSED  = 'Passed',  'Passed'
    FAILED  = 'Failed',  'Failed'
    PENDING = 'Pending', 'Pending'
    NA      = 'N/A',     'N/A'


class Verification(models.TextChoices):
    PASSED  = 'Passed',  'Passed'
    FAILED  = 'Failed',  'Failed'
    PENDING = 'Pending', 'Pending'


class Decision(models.TextChoices):
    AUTHORIZED = 'Authorized',      'Authorized'
    SUPERVISED = 'Supervised only', 'Supervised only'
    RESTRICTED = 'Restricted',      'Restricted'
    PENDING    = 'Pending',         'Pending'


class AuthorizationStatus(models.TextChoices):
    """The register's Current status column; computed, never stored."""
    AUTHORIZED     = 'Authorized',      'Authorized'
    SUPERVISED     = 'Supervised only', 'Supervised only'
    RESTRICTED     = 'Restricted',      'Restricted'
    HOLD           = 'Hold / verify',   'Hold / verify'
    REVIEW_OVERDUE = 'Review overdue',  'Review overdue'
    PENDING        = 'Pending',         'Pending'
    SUPERSEDED     = 'Superseded',      'Superseded'


# The 720-009 task catalogue (also in 720-008), used when no register has been imported.
TASKS = [
    ('T01', 'Pre-work preparation', 'Confirm scope, current instructions and site conditions; identify hazards and brief team',
     'Verify applicable permit, controls, PPE and stop-work conditions'),
    ('T02', 'Preventive maintenance', 'Perform applicable maintenance checks and record defects',
     'Verify safe isolation where required and prevent uncontrolled release'),
    ('T03', 'Corrective maintenance', 'Diagnose fault, select approved repair and verify results',
     'Control energy and fuel exposure before intervention'),
    ('T04', 'Mechanical component replacement', 'Identify compatible part; demonstrate approved replacement and inspection',
     'Control stored energy, fuel release and ignition sources'),
    ('T05', 'Electrical component replacement', 'Identify compatible component and demonstrate approved replacement',
     'Verify electrical isolation and safe restoration; specialist scope where required'),
    ('T06', 'Electrical isolation and LOTO', 'Identify energy sources and demonstrate approved isolation and verification',
     'Prove isolation using approved method; prevent unauthorized re-energization'),
    ('T07', 'Programming and configuration', 'Use approved settings and verify configuration against requirements',
     'Prevent unintended operation; preserve safety functions'),
    ('T08', 'Dispenser decommissioning', 'Demonstrate approved disconnection and preparation for removal',
     'Verify energy and fuel isolation, safe handling and site controls'),
    ('T09', 'Dispenser installation', 'Demonstrate approved positioning, connections and installation checks',
     'Verify lifting, hazardous-area and energy controls before work'),
    ('T10', 'Testing and commissioning', 'Perform applicable approved tests and record acceptance results',
     'Confirm leak and electrical safety checks and controlled energization before release'),
    ('T11', 'Weights and measurements', 'Demonstrate approved measurement method and record results',
     'Control fuel handling; comply with applicable metrology authorization'),
    ('T12', 'Tank-top and associated works', 'Demonstrate approved task sequence and inspect completed work',
     'Control vapour, ignition, spills and access; no confined-space entry without separate authorization'),
    ('T13', 'Permit-to-work implementation', 'Interpret permit scope, conditions, validity and closeout',
     'Stop when permit or controls are invalid; verify required approvals'),
    ('T14', 'Chief of worksite duties', 'Coordinate team, brief tasks, check competence and communicate changes',
     'Stop unsafe work; verify controls and emergency arrangements'),
    ('T15', 'Restoration and handover', 'Verify completion, records and customer handover',
     'Confirm safe restoration, guards, leak checks where applicable and release approval'),
]

EXPIRING_SOON_DAYS = 60
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
EVIDENCE_MIME_TYPES = {'application/pdf', 'image/jpeg', 'image/png', 'image/heic', 'image/heif', 'image/webp'}
