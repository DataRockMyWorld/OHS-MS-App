from django.db import models


class ObservationType(models.TextChoices):
    UNSAFE_ACT       = 'unsafe_act',       'Unsafe act'
    UNSAFE_CONDITION = 'unsafe_condition', 'Unsafe condition'
    NEAR_MISS        = 'near_miss',        'Near miss'
    QUALITY          = 'quality',          'Quality'


class Impact(models.TextChoices):
    SAFETY      = 'safety',      'Safety'
    ENVIRONMENT = 'environment', 'Environment'
    QUALITY     = 'quality',     'Quality'
    ASSETS      = 'assets',      'Assets'
    REPUTATION  = 'reputation',  'Reputation'


class PIStatus(models.TextChoices):
    SUBMITTED      = 'submitted',      'Pending review'
    INFO_REQUESTED = 'info_requested', 'Info requested'
    ACCEPTED       = 'accepted',       'Accepted'
    REJECTED       = 'rejected',       'Rejected'


class IssueStatus(models.TextChoices):
    OPEN   = 'open',   'Open'
    CLOSED = 'closed', 'Closed'


# Review is an HSE decision; the reporter only answers an info request.
VALID_PI_TRANSITIONS: dict[str, list[str]] = {
    PIStatus.SUBMITTED:      [PIStatus.ACCEPTED, PIStatus.REJECTED, PIStatus.INFO_REQUESTED],
    PIStatus.INFO_REQUESTED: [PIStatus.SUBMITTED, PIStatus.REJECTED],
    PIStatus.ACCEPTED:       [PIStatus.SUBMITTED],  # HSE reopens the review
    PIStatus.REJECTED:       [PIStatus.SUBMITTED],
}

ALLOWED_PHOTO_MIME_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif'}
MAX_PHOTO_SIZE_BYTES = 10 * 1024 * 1024
MAX_PHOTOS_PER_PI = 5
