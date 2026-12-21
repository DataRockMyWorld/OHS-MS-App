"""
OHS objectives, targets and programmes (ISO 45001 clause 6.2; GPS-HSF-620).

Mirrors the two GPS workbooks: the 2026 performance record (plan, management
summary, performance monitoring, programme implementation) and the 2027 register
(one table with Q1–Q4 effectiveness scores).
"""
from django.db import models


class YearStatus(models.TextChoices):
    PROPOSED = 'proposed', 'Proposed'
    APPROVED = 'approved', 'Approved'
    CLOSED = 'closed', 'Closed'


class Layout(models.TextChoices):
    """Which GPS workbook a year follows, on import and export."""
    REGISTER = 'register', 'Register with quarterly scores (2027 layout)'
    RECORD = 'record', 'Performance record (2026 layout)'


class Assessment(models.TextChoices):
    """Management's assessment of the objective ('Target assessment' in the 2026 summary)."""
    IN_PROGRESS = 'in_progress', 'In progress'
    ACHIEVED_TO_DATE = 'achieved_to_date', 'Achieved to date'
    ACHIEVED = 'achieved', 'Achieved'
    PARTIALLY = 'partially_achieved', 'Partially achieved'
    NOT_ACHIEVED = 'not_achieved', 'Not achieved'
    INSUFFICIENT = 'insufficient', 'Insufficient evidence'


# A year closes on a conclusion, not on a position "to date".
FINAL_ASSESSMENTS = [Assessment.ACHIEVED, Assessment.PARTIALLY, Assessment.NOT_ACHIEVED, Assessment.INSUFFICIENT]


class Result(models.TextChoices):
    """An indicator's assessment, by the workbook's formula. Calculated, never stored."""
    NOT_SCORED = 'not_scored', 'Not scored'
    INSUFFICIENT = 'insufficient', 'Insufficient evidence'
    ACHIEVED = 'achieved', 'Achieved to date'
    NOT_ACHIEVED = 'not_achieved', 'Not achieved'


class Unit(models.TextChoices):
    PERCENT = 'percent', 'Percent'
    COUNT = 'count', 'Count'
    LITRES = 'litres', 'Litres'
    DAYS = 'days', 'Days'
    MILESTONE = 'milestone', 'Milestone'


class Rule(models.TextChoices):
    AT_LEAST = '>=', '≥ at least'
    AT_MOST = '<=', '≤ at most'
    BELOW = '<', '< less than'


class Source(models.TextChoices):
    MANUAL = 'manual', 'Entered with evidence'
    PI_ACCEPTED = 'pi_accepted', 'PI tracker: accepted PIs ÷ target'


class StepStatus(models.TextChoices):
    NOT_STARTED = 'not_started', 'Not started'
    IN_PROGRESS = 'in_progress', 'In progress'
    COMPLETED = 'completed', 'Completed'
    REPORTED = 'reported_completed', 'Reported completed'
    INCOMPLETE = 'incomplete', 'Incomplete'
    NOT_COMPLETED = 'not_completed', 'Not completed'


STEP_DONE = [StepStatus.COMPLETED, StepStatus.REPORTED]

# The workbook's Score Table.
SCORES = {
    0: 'No action taken',
    1: 'Action taken but ineffective',
    2: 'Action taken and partially effective',
    3: 'Action taken and effective',
}
MAX_SCORE = 3

# Periods an actual can be recorded for: each quarter, each month, or the year to date.
QUARTERS = ['Q1', 'Q2', 'Q3', 'Q4']
MONTHS = [f'M{m:02d}' for m in range(1, 13)]
YEAR_TO_DATE = 'YTD'
PERIODS = [YEAR_TO_DATE, *QUARTERS, *MONTHS]

DOCUMENT_NUMBER = 'GPS-HSF-620'
