from django.db import models


class Kind(models.TextChoices):
    LEGAL = 'legal', 'Legal obligation'
    OTHER = 'other', 'Other requirement'


class Applicability(models.TextChoices):
    TO_VALIDATE = 'to_validate', 'To validate'
    DIRECT = 'direct', 'Direct'
    CONDITIONAL = 'conditional', 'Conditional'
    CONTRACTUAL = 'contractual', 'Client / contractual'
    NOT_APPLICABLE = 'not_applicable', 'Not applicable'


# Applicability decisions that need a recorded reason (workbook app-fields sheet; HSP-613).
REASON_REQUIRED = {Applicability.CONDITIONAL, Applicability.NOT_APPLICABLE}
APPLICABLE = {Applicability.DIRECT, Applicability.CONDITIONAL, Applicability.CONTRACTUAL}


class ComplianceStatus(models.TextChoices):
    """The workbook's values. HSP-613 has no 'partially compliant'; it counts as a gap, never as met."""
    NOT_ASSESSED = 'not_assessed', 'Not assessed'
    COMPLIANT = 'compliant', 'Compliant'
    PARTIALLY_COMPLIANT = 'partially_compliant', 'Partially compliant'
    NON_COMPLIANT = 'non_compliant', 'Noncompliant'
    NOT_APPLICABLE = 'not_applicable', 'Not applicable'


GAP_STATUSES = {ComplianceStatus.PARTIALLY_COMPLIANT, ComplianceStatus.NON_COMPLIANT}


class Priority(models.TextChoices):
    TO_PRIORITISE = 'to_prioritise', 'To prioritise'
    CRITICAL = 'critical', 'Critical'
    HIGH = 'high', 'High'
    MEDIUM = 'medium', 'Medium'
    LOW = 'low', 'Low'


class ReviewKind(models.TextChoices):
    QUARTERLY = 'quarterly', 'Quarterly change and action check'
    EVALUATION = 'evaluation', 'Six-monthly compliance evaluation'


# HSP-613: changes and actions checked at least quarterly; formal evaluation at least every six months.
QUARTERLY_INTERVAL_DAYS = 91
EVALUATION_INTERVAL_DAYS = 182
REVIEW_DUE_SOON_DAYS = 14
# Renewal alerts as in the workbook's 06 sheet: ≤60 days, ≤30 days, expired.
RENEWAL_WARN_DAYS = (60, 30)

DOCUMENT_NUMBER = 'GPS-HSF-615-01'

# The workbook's own fills (conditional formatting), reused by the export and the app.
STATUS_FILL = {
    ComplianceStatus.COMPLIANT: 'DDF1E3',
    ComplianceStatus.PARTIALLY_COMPLIANT: 'F6D7D7',
    ComplianceStatus.NON_COMPLIANT: 'F6D7D7',
    ComplianceStatus.NOT_ASSESSED: 'FFF2CC',
}
HEADER_FILL, TITLE_FILL, NOTE_FILL, INK = '275A75', '16374C', 'E8F1F5', '16374C'
