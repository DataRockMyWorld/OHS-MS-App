"""
Context of the organization (GPS-HSP-400) and risks and opportunities (GPS-HSP-610).

The three registers mirror the GPS workbooks:
- GPS-HSF-410-001 internal and external issues (clause 4.1)
- GPS-HSF-420-001 needs and expectations of interested parties (clause 4.2)
- GPS-HSF-610-001 risks and opportunities on issues and interested parties (clause 6.1)
"""
from django.db import models


class Register(models.TextChoices):
    ISSUES = 'issues', 'Internal & external issues (GPS-HSF-410-001)'
    PARTIES = 'parties', 'Interested parties (GPS-HSF-420-001)'
    RISKS = 'risks', 'Risks & opportunities (GPS-HSF-610-001)'
    HIRA = 'hira', 'Hazard identification and risk assessment (GPS HIRA)'
    LEGAL = 'legal', 'Legal and other requirements (GPS-HSF-615-01)'
    OBJECTIVES = 'objectives', 'Objectives, targets and programmes (GPS-HSF-620)'
    TRAINING = 'training', 'Competence and training management (GPS-HRF-720-004)'


REGISTER_DOCUMENT_NUMBERS = {
    Register.ISSUES: 'GPS-HSF-410-001',
    Register.PARTIES: 'GPS-HSF-420-001',
    Register.RISKS: 'GPS-HSF-610-001',
    Register.HIRA: 'GPS-HSF-612-001',
    Register.LEGAL: 'GPS-HSF-615-01',
    Register.OBJECTIVES: 'GPS-HSF-620',
    Register.TRAINING: 'GPS-HRF-720-004',
}


class Scope(models.TextChoices):
    INTERNAL = 'internal', 'Internal'
    EXTERNAL = 'external', 'External'


class Swot(models.TextChoices):
    STRENGTH = 'strength', 'Strength'
    WEAKNESS = 'weakness', 'Weakness'
    OPPORTUNITY = 'opportunity', 'Opportunity'
    THREAT = 'threat', 'Threat'


class EntryStatus(models.TextChoices):
    """The workbook's FINAL STATUS (OPEN/CLOSED/NA)."""
    OPEN = 'open', 'Open'
    CLOSED = 'closed', 'Closed'
    NA = 'na', 'NA'


class EngagementPriority(models.TextChoices):
    """Power / interest ranking (420 'Priority Matrix'). Supports engagement only (HSP-400 §7)."""
    MANAGE_CLOSELY = 'manage_closely', 'Manage closely'
    KEEP_SATISFIED = 'keep_satisfied', 'Keep satisfied'
    KEEP_INFORMED = 'keep_informed', 'Keep informed'
    MONITOR = 'monitor', 'Monitor'


class OpportunityPriority(models.TextChoices):
    """HSP-610 §8."""
    HIGH = 'high', 'High'
    MEDIUM = 'medium', 'Medium'
    LOW = 'low', 'Low'


class OpportunityDecision(models.TextChoices):
    PURSUE = 'pursue', 'Pursue'
    DEFER = 'defer', 'Defer'
    DECLINE = 'decline', 'Decline'


class Effectiveness(models.TextChoices):
    """Quarterly evaluation of risk & opportunity actions (610 Q1–Q4, HSP-610 §10)."""
    EFFECTIVE = 'effective', 'Effective'
    PARTIALLY = 'partially_effective', 'Partially effective'
    NOT_EFFECTIVE = 'not_effective', 'Not effective'


class EventKind(models.TextChoices):
    CREATED = 'created', 'Created'
    UPDATED = 'updated', 'Updated'
    DELETED = 'deleted', 'Deleted'
    IMPORTED = 'imported', 'Imported from Excel'
    QUARTER = 'quarter', 'Quarterly effectiveness review'
    RESIDUAL = 'residual', 'Residual risk verified'
    EVALUATED = 'evaluated', 'Compliance evaluated'
    AI = 'ai', 'AI suggestion accepted'
    APPROVED = 'approved', 'Approval recorded'
    CLOSED = 'closed', 'Year closed'
    MEASURED = 'measured', 'Figure recorded'
    SCORED = 'scored', 'Quarterly effectiveness scored'
    CONTROL = 'control', 'Document control updated'


class ControlStatus(models.TextChoices):
    DRAFT = 'draft', 'Draft — not approved'
    APPROVED = 'approved', 'Approved'


class ImportStatus(models.TextChoices):
    PREVIEWED = 'previewed', 'Previewed'
    APPLIED = 'applied', 'Applied'
    DISCARDED = 'discarded', 'Discarded'


# Ref formats. Issues keep the workbook's INT-/EXT- refs; interested parties use
# IP-I-/IP-E- (as in the 610 register) so the two never collide.
ISSUE_PREFIX = {Scope.INTERNAL: 'INT', Scope.EXTERNAL: 'EXT'}
PARTY_PREFIX = {Scope.INTERNAL: 'IP-I', Scope.EXTERNAL: 'IP-E'}
STANDALONE_RISK_PREFIX = 'RO'

# Review timing.
REVIEW_DUE_SOON_DAYS = 30
CONTEXT_REVIEW_INTERVAL_DAYS = 365  # HSP-400 §10: annually

# Default 5 × 5 matrix (GPS HIRA Operations Rev02, "GPS OH&S 5x5 Matrix"): the
# band of each cell is stored per organization and can be changed by the HSE
# Manager; these are only the starting values.
DEFAULT_BANDS = [
    # code, label, tone, guidance
    ('acceptable', 'Acceptable', 'low', 'Maintain controls; improve where reasonably practicable.'),
    ('medium', 'Medium', 'medium', 'Plan additional controls and monitor priority.'),
    ('high', 'High', 'high', 'Do not start or continue uncontrolled work; implement controls and reassess.'),
]


def default_band(probability: int, effect: int) -> str:
    score = probability * effect
    return 'acceptable' if score <= 5 else 'medium' if score <= 15 else 'high'


PROBABILITY_LABELS = {1: 'Rare', 2: 'Unlikely', 3: 'Possible', 4: 'Likely', 5: 'Almost certain'}
EFFECT_LABELS = {1: 'Insignificant', 2: 'Minor', 3: 'Moderate', 4: 'Major', 5: 'Catastrophic'}
