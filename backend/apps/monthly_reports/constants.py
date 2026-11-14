from django.db import models


class ReportStatus(models.TextChoices):
    DRAFT    = 'draft',    'Draft'
    APPROVED = 'approved', 'Approved'


class PdfStatus(models.TextChoices):
    PENDING = 'pending', 'Being generated'
    READY   = 'ready',   'Ready'
    FAILED  = 'failed',  'Failed'


class ReportEvent(models.TextChoices):
    CREATED    = 'created',    'Draft started'
    APPROVED   = 'approved',   'Approved and locked'
    CORRECTION = 'correction', 'Correction started'
    PDF        = 'pdf',        'PDF generated'


# Figures GPS enters each month because the app doesn't capture them (prototype
# "monthly inputs"). Created for an organization the first time its inputs are
# listed; the HSE Manager can rename, add or retire them.
DEFAULT_INPUTS = [
    ('jobs_completed', 'Jobs completed', 'count', 'Field jobs completed in the month'),
    ('toolbox_talks', 'Toolbox talks held', 'count', ''),
    ('permits_issued', 'Permits to work issued', 'count', ''),
    ('hours_worked', 'Hours worked', 'hours', 'Total person-hours, used for LTIFR and TRIFR'),
]
HOURS_WORKED = 'hours_worked'

# Recordable = beyond first aid (first-aid cases are counted separately).
RECORDABLE_TYPES = ['injury', 'medical_treatment', 'lost_time_injury', 'fatality']
RATE_BASIS_HOURS = 1_000_000
