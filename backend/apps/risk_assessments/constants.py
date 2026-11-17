"""
Hazard identification, risk assessment and determining controls (GPS-HSP-612).

The register mirrors the GPS HIRA workbook (Operations Rev02): one assessment
per sheet (OH&S Head Office, Pre-work, Field Work), one hazard per row. Ratings
use the organization's 5 × 5 matrix shared with the risk & opportunity
register (apps.context); bands are looked up, never stored.
"""
from django.db import models


class Acceptance(models.TextChoices):
    """HSP-612 §7: the decision on the current residual risk."""
    ACCEPTED = 'accepted', 'Accepted — proceed within the assessment'
    CONDITIONAL = 'conditional', 'Accepted with interim controls'
    NOT_ACCEPTED = 'not_accepted', 'Not accepted — work must not proceed'


# Six-monthly formal review (HSP-612 §10).
HIRA_REVIEW_INTERVAL_DAYS = 182
REVIEW_DUE_SOON_DAYS = 30

# Excel fills of the GPS HIRA workbook (conditional formatting on the rating and band columns).
RATING_FILL = {'low': '00B050', 'medium': 'FFFF00', 'high': 'FF0000'}
BAND_FILL = {'low': 'D9EAD3', 'medium': 'FFF2CC', 'high': 'F4CCCC'}
