"""
Competence, training and awareness (ISO 45001 clause 7.2/7.3), following
GPS-HSP-720.
"""
from django.db import models


class RequirementKind(models.TextChoices):
    INDUCTION = 'induction', 'Induction'
    AWARENESS = 'awareness', 'Awareness'
    COURSE    = 'course',    'Training course'
    PRACTICAL = 'practical', 'Practical task competence'
    LICENCE   = 'licence',   'Licence or certificate'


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
    PLANNED   = 'planned',   'Planned'
    HELD      = 'held',      'Held'
    CANCELLED = 'cancelled', 'Cancelled'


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
    AUTHORIZED    = 'authorized',    'Independent work authorized'
    REVOKED       = 'revoked',       'Authorization withdrawn'
    RESTRICTION   = 'restriction',   'Restrictions changed'
    APPLICABILITY = 'applicability', 'Applicability changed'


# Cell status in the matrix (symbols and words, never colour alone).
class CellStatus(models.TextChoices):
    NOT_REQUIRED   = 'not_required',   'Not required'
    NOT_APPLICABLE = 'not_applicable', 'Not applicable'
    NOT_DONE       = 'not_done',       'Not completed'
    EXPIRED        = 'expired',        'Expired'
    CURRENT        = 'current',        'Current'


EXPIRING_SOON_DAYS = 60
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
EVIDENCE_MIME_TYPES = {'application/pdf', 'image/jpeg', 'image/png', 'image/heic', 'image/heif', 'image/webp'}

# Starter requirements from HSP-720 §4/§5 (no role assignments, no intervals:
# HSE and Operations confirm task criteria, roles and refresher timing before use).
STARTER_REQUIREMENTS = [
    ('Company and OHS induction', RequirementKind.INDUCTION, True, False, True,
     'Responsibilities, policy and objectives, hazards and controls, reporting, emergency arrangements, site conduct, '
     'document access and stopping work in imminent serious danger. Completion and understanding recorded.'),
    ('PPE use, care and limitations', RequirementKind.COURSE, False, False, False,
     'Baseline kit: uniform, safety boots, reflective garment, helmet and gloves; HIRA adds task-specific protection.'),
    ('Fuel and ignition hazards', RequirementKind.COURSE, True, False, True, ''),
    ('Isolation and lockout/tagout', RequirementKind.PRACTICAL, True, True, True, ''),
    ('Task risk assessment and permit-to-work interfaces', RequirementKind.PRACTICAL, True, False, True, ''),
    ('Pump installation, maintenance and repair — safe methods', RequirementKind.PRACTICAL, True, True, True, ''),
    ('Tank top engineering — safe methods', RequirementKind.PRACTICAL, True, True, True, ''),
    ('Verified driving entitlement', RequirementKind.LICENCE, False, False, True,
     'Licence checked for relevance and currency; record the expiry date.'),
    ('Vehicle checks, safe driving and journey management', RequirementKind.COURSE, True, False, False, ''),
    ('Site assessment and toolbox-talk delivery', RequirementKind.PRACTICAL, True, False, False, 'Chief of Worksite / supervisors.'),
    ('Office fire safety and welfare', RequirementKind.AWARENESS, False, False, False, ''),
    ('Storage and manual handling', RequirementKind.COURSE, True, False, False, ''),
]
