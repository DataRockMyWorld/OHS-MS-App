"""
Control of documented information (ISO 45001 clause 7.5), following GPS-HSP-750.
"""
from django.db import models


class DocumentCategory(models.TextChoices):
    POLICY                = 'policy',                'Policy'
    MANUAL                = 'manual',                'System manual'
    SYSTEM_PROCEDURE      = 'system_procedure',      'OHS system procedure'
    OPERATIONAL_SOP       = 'operational_sop',       'Operational SOP'
    WORK_INSTRUCTION      = 'work_instruction',      'Operational work instruction'
    FUNCTIONAL_SOP        = 'functional_sop',        'OHS functional SOP'
    FORM                  = 'form',                  'Form / checklist'
    TEMPORARY_INSTRUCTION = 'temporary_instruction', 'Temporary instruction'
    OTHER                 = 'other',                 'Other controlled document'
    EXTERNAL              = 'external',              'External document'


# Who approves each type (HSP-750 §3). Categories without a fixed authority
# (functional SOPs, temporary instructions, other) take one when created;
# exceptions are settled by the approval matrix or a recorded MD delegation.
DEFAULT_APPROVAL_AUTHORITY: dict[str, str] = {
    DocumentCategory.POLICY:           'Managing Director',
    DocumentCategory.MANUAL:           'Managing Director',
    DocumentCategory.SYSTEM_PROCEDURE: 'Managing Director',
    DocumentCategory.OPERATIONAL_SOP:  'Operations Manager',
    DocumentCategory.WORK_INSTRUCTION: 'Operations Manager',
    DocumentCategory.FORM:             'HSE Manager',
}

# What the technical review is called for each type (HSP-750 §3, §5).
TECHNICAL_REVIEW_LABEL: dict[str, str] = {
    DocumentCategory.OPERATIONAL_SOP:  'Technical review (senior technician or other competent reviewer)',
    DocumentCategory.WORK_INSTRUCTION: 'Technical review (senior technician or other competent reviewer)',
    DocumentCategory.FORM:             'Process owner confirms practical use',
}
DEFAULT_TECHNICAL_REVIEW_LABEL = 'Process owner technical review'

# Internal documents follow the review and approval route; external documents
# have their source and edition checked; temporary instructions need recorded
# authorization and a validity period.
INTERNAL_CATEGORIES = frozenset(c for c in DocumentCategory.values if c != DocumentCategory.EXTERNAL)


class RevisionStatus(models.TextChoices):
    DRAFT     = 'draft',     'Draft'
    APPROVED  = 'approved',  'Approval recorded'
    RELEASED  = 'released',  'Released'
    CANCELLED = 'cancelled', 'Cancelled'


class RevisionState(models.TextChoices):
    """What a revision is today: released revisions are scheduled, current or superseded by date."""
    DRAFT      = 'draft',      'Draft'
    APPROVED   = 'approved',   'Approval recorded'
    SCHEDULED  = 'scheduled',  'Scheduled'
    CURRENT    = 'current',    'Current'
    SUPERSEDED = 'superseded', 'Superseded'
    EXPIRED    = 'expired',    'Expired'
    WITHDRAWN  = 'withdrawn',  'Withdrawn'
    CANCELLED  = 'cancelled',  'Cancelled'


class ChangeType(models.TextChoices):
    NEW         = 'new',         'First issue'
    SUBSTANTIVE = 'substantive', 'Change'
    EDITORIAL   = 'editorial',   'Editorial correction'


class ReviewTrigger(models.TextChoices):
    PERIODIC     = 'periodic',     'Scheduled review'
    LAW          = 'law',          'Change in law'
    ISO          = 'iso',          'Change in ISO requirements'
    CUSTOMER     = 'customer',     'Customer rules'
    EQUIPMENT    = 'equipment',    'Equipment or manufacturer instructions'
    WORK_METHOD  = 'work_method',  'Work method'
    HAZARD       = 'hazard',       'New or changed hazard'
    INCIDENT     = 'incident',     'Incident'
    AUDIT        = 'audit',        'Audit finding'
    ORGANIZATION = 'organization', 'Organization or responsibilities'
    OTHER        = 'other',        'Other'


class ReviewOutcome(models.TextChoices):
    NO_CHANGE         = 'no_change',         'Reviewed, no change'
    REVISION_REQUIRED = 'revision_required', 'Revision required'


class ChangeRequestStatus(models.TextChoices):
    SUBMITTED   = 'submitted',   'Submitted'
    ACCEPTED    = 'accepted',    'Accepted, draft started'
    DECLINED    = 'declined',    'Declined'
    IMPLEMENTED = 'implemented', 'Implemented'


class CopyMedium(models.TextChoices):
    PRINTED = 'printed', 'Printed copy'
    OFFLINE = 'offline', 'Offline copy on a device'


class DistributionMethod(models.TextChoices):
    APP      = 'app',      'App notification'
    EMAIL    = 'email',    'Email or link'
    BRIEFING = 'briefing', 'Briefing / toolbox talk'
    OTHER    = 'other',    'Other'


class DocumentEvent(models.TextChoices):
    CREATED          = 'created',          'Document registered'
    UPDATED          = 'updated',          'Register details changed'
    DRAFT_STARTED    = 'draft_started',    'Draft started'
    FILE_UPLOADED    = 'file_uploaded',    'File uploaded'
    APPROVAL         = 'approval',         'Approval recorded'
    RETURNED         = 'returned',         'Returned to draft'
    RELEASED         = 'released',         'Released'
    CANCELLED        = 'cancelled',        'Revision cancelled'
    REVIEWED         = 'reviewed',         'Review recorded'
    WITHDRAWN        = 'withdrawn',        'Document withdrawn'
    COPY_ISSUED      = 'copy_issued',      'Controlled copy issued'
    COPY_WITHDRAWN   = 'copy_withdrawn',   'Controlled copy withdrawn'
    DISTRIBUTED      = 'distributed',      'Distribution recorded'
    CONTENT_SAVED    = 'content_saved',    'Text changed'
    IMPORTED         = 'imported',         'Imported from Word'


# What the cover says under DOCUMENT TYPE.
PRINTED_TYPE: dict[str, str] = {
    DocumentCategory.POLICY:                'POLICY',
    DocumentCategory.MANUAL:                'SYSTEM MANUAL',
    DocumentCategory.SYSTEM_PROCEDURE:      'SYSTEM PROCEDURE',
    DocumentCategory.OPERATIONAL_SOP:       'OPERATIONS STANDARD OPERATING PROCEDURE',
    DocumentCategory.WORK_INSTRUCTION:      'WORK INSTRUCTION',
    DocumentCategory.FUNCTIONAL_SOP:        'STANDARD OPERATING PROCEDURE',
    DocumentCategory.FORM:                  'FORM',
    DocumentCategory.TEMPORARY_INSTRUCTION: 'TEMPORARY INSTRUCTION',
    DocumentCategory.OTHER:                 'CONTROLLED DOCUMENT',
}

# SOPs and instructions print the document number in the footer band, a Contents
# page and numbered sub-sections (as the approved GPS-OPS-SOP PDFs).
SOP_LAYOUT_CATEGORIES = frozenset({
    DocumentCategory.OPERATIONAL_SOP, DocumentCategory.WORK_INSTRUCTION, DocumentCategory.FUNCTIONAL_SOP,
})

# Who owns a document when an import doesn't say (the preparer otherwise).
DEFAULT_OWNER_ROLE: dict[str, str] = {
    DocumentCategory.OPERATIONAL_SOP:  'Operations Manager',
    DocumentCategory.WORK_INSTRUCTION: 'Operations Manager',
}

# The Managing Director's approval covers any document: approving above the
# required authority needs no delegation.
TOP_APPROVAL_AUTHORITY = 'Managing Director'

DOCX_MIME_TYPES = {'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/zip'}
LOGO_MIME_TYPES = {'image/png', 'image/jpeg'}
PDF_MIME_TYPES = {'application/pdf'}
SOURCE_MIME_TYPES = {
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/vnd.ms-powerpoint',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'application/vnd.oasis.opendocument.text',
    'application/vnd.oasis.opendocument.spreadsheet',
}
EVIDENCE_MIME_TYPES = PDF_MIME_TYPES | {'image/jpeg', 'image/png', 'message/rfc822'}
RECORD_MIME_TYPES = PDF_MIME_TYPES | {'image/jpeg', 'image/png', 'image/heic', 'image/heif', 'image/webp'}
MAX_DOCUMENT_BYTES = 25 * 1024 * 1024
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
MAX_RECORD_BYTES = 15 * 1024 * 1024

DEFAULT_REVIEW_PERIOD_MONTHS = 24
REVIEW_DUE_SOON_DAYS = 30
