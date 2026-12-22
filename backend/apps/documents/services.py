"""
Control of documented information, following GPS-HSP-750.

Rules:
- Every controlled document has a permanent ID. The ID and title stay the same
  across revisions; Rev 0 is the first approved issue, +1 for each revision.
- A draft has no authority. Approval happens outside the app (signature or
  traceable electronic approval); HSE records it with evidence. The author
  may not be the sole reviewer and approver. An approver other than the type's
  approval authority needs a recorded delegation.
- Releasing records publication; it doesn't replace the approver's authority.
  A released revision is scheduled until its effective date, then current;
  it is superseded when a later revision takes effect. Files are fixed once
  approval is recorded.
- Superseded revisions, drafts and approval evidence are visible only to the
  document controllers (``documents.maintain``; ``ohs.manage`` implies it).
- Reviews are due every review period (default two years) and when triggered;
  a no-change review moves the next review date.
- Every change writes a DocumentHistory row.
"""
import calendar
import hashlib
import os
import re
from dataclasses import dataclass
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.accounts.models import Notification, NotificationType
from apps.accounts.services import AccessService
from apps.core.numbering import next_reference
from . import pdf as document_pdf
from .content import ContentError, clean as clean_content, duplicate as duplicate_content
from .constants import (
    ChangeRequestStatus,
    ChangeType,
    DEFAULT_APPROVAL_AUTHORITY,
    DEFAULT_OWNER_ROLE,
    SOP_LAYOUT_CATEGORIES,
    TOP_APPROVAL_AUTHORITY,
    DistributionMethod,
    DocumentCategory,
    DocumentEvent,
    EVIDENCE_MIME_TYPES,
    INTERNAL_CATEGORIES,
    MAX_DOCUMENT_BYTES,
    MAX_EVIDENCE_BYTES,
    MAX_RECORD_BYTES,
    LOGO_MIME_TYPES,
    PDF_MIME_TYPES,
    PRINTED_TYPE,
    RECORD_MIME_TYPES,
    REVIEW_DUE_SOON_DAYS,
    ReviewOutcome,
    RevisionState,
    RevisionStatus,
    SOURCE_MIME_TYPES,
)
from .models import (
    ControlledCopy,
    DistributionRecord,
    Document,
    DocumentChangeRequest,
    DocumentControlSettings,
    DocumentHistory,
    DocumentReview,
    DocumentRevision,
    Record,
    RecordClass,
    RecordFile,
    RevisionHistoryEntry,
)

User = get_user_model()

SOURCE_EXTENSIONS = {'.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.odt', '.ods'}
DOC_NUMBER_RE = re.compile(r'^[A-Z0-9][A-Z0-9-]*$')


class DocumentServiceError(Exception):
    pass


class DocumentPermissionError(DocumentServiceError):
    pass


# ── Helpers ───────────────────────────────────────────────────────────────────

def add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def is_controller(user) -> bool:
    return user.has_capability(Capability.DOCUMENTS_MAINTAIN)


def sees_register(user) -> bool:
    """The whole register (drafts, withdrawn documents, history), not only what is in effect."""
    return user.has_capability(Capability.REGISTERS_VIEW) or is_controller(user)


def _require(user, capability: str, message: str) -> None:
    if not user.has_capability(capability):
        raise DocumentPermissionError(message)


def _same_person(a: str, b: str) -> bool:
    return bool(a and b) and ' '.join(a.lower().split()) == ' '.join(b.lower().split())


def _may_approve(authority: str, role: str) -> bool:
    """The required authority, or the Managing Director above it."""
    return not authority or _same_person(authority, role) or _same_person(TOP_APPROVAL_AUTHORITY, role)


def _above_authority(authority: str, role: str) -> bool:
    return bool(authority) and not _same_person(authority, role) and _same_person(TOP_APPROVAL_AUTHORITY, role)


def _history(document: Document, event: str, actor, comment: str = '', revision=None) -> None:
    DocumentHistory.objects.create(
        organization_id=document.organization_id, document=document, revision=revision,
        event=event, actor=actor, comment=comment,
    )


def _notify(user_ids, organization_id, title: str, body: str, link: str) -> None:
    Notification.objects.bulk_create([
        Notification(
            user_id=uid, organization_id=organization_id, notification_type=NotificationType.GENERAL,
            title=title, body=body, link=link,
        )
        for uid in user_ids
    ])


def check_upload(file, *, allowed: set[str], max_bytes: int, label: str, extensions: set[str] = frozenset()) -> str:
    """Validate an upload and return its SHA-256. PDFs must really be PDFs."""
    ext = os.path.splitext(file.name or '')[1].lower()
    if file.content_type not in allowed and ext not in extensions:
        raise DocumentServiceError(f"{label}: this file type isn't accepted ({file.content_type or ext}).")
    if file.size > max_bytes:
        raise DocumentServiceError(f'{label} must be {max_bytes // (1024 * 1024)} MB or smaller.')
    digest = hashlib.sha256()
    for chunk in file.chunks():
        digest.update(chunk)
    file.seek(0)
    if file.content_type in PDF_MIME_TYPES and file.read(5) != b'%PDF-':
        raise DocumentServiceError(f'{label} is not a valid PDF.')
    file.seek(0)
    return digest.hexdigest()


# ── Revision states ─────────────────────────────────────────────────────────────

@dataclass
class RevisionInfo:
    state: str
    superseded_on: date | None = None


def revision_states(document: Document, revisions=None, today: date | None = None) -> dict:
    """
    What each revision is today. Released revisions are scheduled until their
    effective date; the latest one in effect is current (or expired, for a
    temporary instruction past its validity, or withdrawn); the rest are
    superseded from the date the next one took effect.
    """
    today = today or timezone.localdate()
    revisions = list(document.revisions.all() if revisions is None else revisions)
    started = sorted(
        (r for r in revisions if r.status == RevisionStatus.RELEASED and r.effective_date <= today),
        key=lambda r: (r.effective_date, r.revision_number),
    )
    latest = started[-1] if started else None
    states = {}
    for r in revisions:
        if r.status != RevisionStatus.RELEASED:
            states[r.id] = RevisionInfo(r.status)
        elif r.effective_date > today:
            states[r.id] = RevisionInfo(RevisionState.SCHEDULED)
        elif r is latest:
            if document.is_withdrawn:
                states[r.id] = RevisionInfo(RevisionState.WITHDRAWN)
            elif r.valid_until and r.valid_until < today:
                states[r.id] = RevisionInfo(RevisionState.EXPIRED)
            else:
                states[r.id] = RevisionInfo(RevisionState.CURRENT)
        else:
            following = started[started.index(r) + 1]
            states[r.id] = RevisionInfo(RevisionState.SUPERSEDED, following.effective_date)
    return states


def current_revision(document: Document, revisions=None, today: date | None = None):
    """The revision staff should use today, or None."""
    revisions = list(document.revisions.all() if revisions is None else revisions)
    states = revision_states(document, revisions, today)
    return next((r for r in revisions if states[r.id].state == RevisionState.CURRENT), None)


def can_read_revision_file(user, document: Document, revision: DocumentRevision) -> bool:
    """Members read the current revision; drafts, scheduled and superseded revisions are restricted."""
    if is_controller(user):
        return True
    return revision_states(document).get(revision.id, RevisionInfo('')).state == RevisionState.CURRENT


def audience_member_ids(document: Document, on: date | None = None) -> list:
    on = on or timezone.localdate()
    members = User.objects.filter(organization_id=document.organization_id, is_active=True).exclude(role='super_admin')
    if document.audience_all:
        return list(members.values_list('id', flat=True))
    roles = set(document.audience_job_roles.values_list('id', flat=True))
    return [m.id for m in members if (role := AccessService.job_role_on(m, on)) and role.id in roles]


# ── Register ────────────────────────────────────────────────────────────────────


# ── Documents written in the app ────────────────────────────────────────────────

SMALL_WORDS = {'a', 'an', 'and', 'as', 'at', 'by', 'for', 'in', 'of', 'on', 'or', 'the', 'to', 'with'}
ACRONYMS = {'OHS', 'HSE', 'ISO', 'PPE', 'SOP', 'HIRA', 'MD', 'GPS'}


def title_case(text: str) -> str:
    """'HAZARD IDENTIFICATION, RISK ASSESSMENT AND CONTROL' → 'Hazard Identification, Risk Assessment and Control'."""
    words = text.split()
    out = []
    for index, word in enumerate(words):
        core = word.strip(',.;:()')
        if core.upper() in ACRONYMS:
            out.append(word.upper())
        elif index and core.lower() in SMALL_WORDS:
            out.append(word.lower())
        else:
            out.append('-'.join(part[:1].upper() + part[1:].lower() for part in word.split('-')))
    return ' '.join(out)


def revision_label(number: int) -> str:
    return f'{number:02d}'


def _logo_bytes(organization_id) -> bytes | None:
    settings = DocumentControlSettings.objects.filter(organization_id=organization_id).first()
    if not settings or not settings.logo:
        return None
    try:
        with settings.logo.open('rb') as handle:
            return handle.read()
    except OSError:
        return None


def pdf_data(revision: DocumentRevision) -> dict:
    """Everything the PDF prints, read from the register and the revision's own record."""
    document = revision.document
    draft = revision.status == RevisionStatus.DRAFT
    author = revision.author_name or (revision.author.full_name if revision.author else '')

    history = {}
    for entry in document.history_entries.all():
        history[entry.revision_label] = {
            'revision': entry.revision_label, 'date': entry.entry_date, 'description': entry.description,
            'prepared': entry.prepared_by, 'reviewed': entry.reviewed_by, 'approved': entry.approved_by,
        }
    earlier = document.revisions.filter(
        status=RevisionStatus.RELEASED, revision_number__lt=revision.revision_number,
    )
    for rev in list(earlier) + [revision]:
        label = revision_label(rev.revision_number)
        history[label] = {
            'revision': label, 'date': rev.approved_on, 'description': rev.change_summary,
            'prepared': rev.author_name or (rev.author.full_name if rev.author else ''),
            'reviewed': rev.technical_reviewer_name,
            'approved': '' if rev.status == RevisionStatus.DRAFT else rev.approver_name,
        }
    rows = [history[key] for key in sorted(history, key=lambda k: (not k.isdigit(), int(k) if k.isdigit() else 0, k))]

    return {
        'organization': document.organization.name,
        'doc_number': document.doc_number,
        'title': document.title,
        'type_label': PRINTED_TYPE.get(document.category, 'CONTROLLED DOCUMENT'),
        'revision_label': revision_label(revision.revision_number),
        'effective_date': None if draft else revision.effective_date,
        'prepared': {'name': author, 'role': revision.author_role, 'date': revision.prepared_on},
        'reviewed': {'name': revision.technical_reviewer_name, 'role': revision.technical_reviewer_role,
                     'date': revision.technical_reviewed_on},
        'approved': ({'name': '', 'role': document.approval_authority, 'date': None} if draft else
                     {'name': revision.approver_name, 'role': revision.approver_role, 'date': revision.approved_on}),
        'history': rows,
        'content': revision.content,
        'layout': 'sop' if document.category in SOP_LAYOUT_CATEGORIES else 'procedure',
        'draft': draft,
        'logo': _logo_bytes(document.organization_id),
    }


def render_revision_pdf(revision: DocumentRevision) -> bytes:
    if revision.content is None:
        raise DocumentServiceError('This revision is controlled as an uploaded PDF; it has no text to print.')
    return document_pdf.render(pdf_data(revision))


def _store_pdf(revision: DocumentRevision) -> None:
    """Generate the controlled PDF of an approved revision, with its fingerprint. Saved by the caller."""
    content = render_revision_pdf(revision)
    name = f'{revision.document.doc_number}_Rev{revision_label(revision.revision_number)}.pdf'
    if revision.file:
        revision.file.delete(save=False)
    revision.file.save(name, ContentFile(content), save=False)
    revision.file_name, revision.file_size = name, len(content)
    revision.file_sha256 = hashlib.sha256(content).hexdigest()


class DocumentService:

    @staticmethod
    def settings_for(organization_id) -> DocumentControlSettings:
        return DocumentControlSettings.objects.get_or_create(organization_id=organization_id)[0]

    @staticmethod
    def update_settings(*, organization_id, data: dict, by) -> DocumentControlSettings:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager changes document numbering.')
        settings = DocumentService.settings_for(organization_id)
        if 'id_prefix' in data:
            prefix = data['id_prefix'].strip().upper()
            if prefix and not re.fullmatch(r'[A-Z0-9]{1,10}', prefix):
                raise DocumentServiceError('The prefix may contain only letters and digits.')
            settings.id_prefix = prefix
        if 'review_period_months' in data:
            settings.review_period_months = data['review_period_months']
        settings.updated_by = by
        settings.save()
        return settings

    @staticmethod
    def suggest_number(*, organization_id, category: str, parent: Document | None = None, clause: str = '') -> dict:
        """
        The next ID by HSP-750 §4. The document controller confirms it before
        release; categories without a pattern are numbered by hand.
        """
        prefix = DocumentService.settings_for(organization_id).id_prefix
        if not prefix:
            return {'suggestion': None, 'pattern': None,
                    'note': 'Set the document ID prefix (for example GPS) to get suggested IDs.'}
        existing = set(Document.objects.filter(organization_id=organization_id).values_list('doc_number', flat=True))

        def next_in(stem: str, width: int) -> str:
            pattern = re.compile(rf'^{re.escape(stem)}(\d{{{width}}})$')
            numbers = [int(m.group(1)) for n in existing if (m := pattern.match(n))]
            return f'{stem}{(max(numbers) + 1 if numbers else 1):0{width}d}'

        sequential = {
            DocumentCategory.OPERATIONAL_SOP: (f'{prefix}-OPS-SOP', f'{prefix}-OPS-SOPNN'),
            DocumentCategory.WORK_INSTRUCTION: (f'{prefix}-OPS-WI', f'{prefix}-OPS-WINN'),
            DocumentCategory.FUNCTIONAL_SOP: (f'{prefix}-HSE-SOP', f'{prefix}-HSE-SOPNN'),
        }
        if category in sequential:
            stem, pattern = sequential[category]
            return {'suggestion': next_in(stem, 2), 'pattern': pattern, 'note': ''}
        if category == DocumentCategory.SYSTEM_PROCEDURE:
            pattern = f'{prefix}-HSP-NNN'
            if not re.fullmatch(r'\d{3}', clause or ''):
                return {'suggestion': None, 'pattern': pattern,
                        'note': 'NNN is the three-digit ISO 45001 clause (for example 750 for clause 7.5).'}
            number = f'{prefix}-HSP-{clause}'
            return {'suggestion': number, 'pattern': pattern,
                    'note': f'{number} is already registered.' if number in existing else ''}
        if category == DocumentCategory.FORM:
            if parent is None:
                return {'suggestion': None, 'pattern': f'{prefix}-HSF-NNN-NN or <parent ID>-FNN',
                        'note': 'Choose the procedure or SOP the form belongs to.'}
            match = re.fullmatch(rf'{re.escape(prefix)}-HSP-(\d{{3}})', parent.doc_number)
            if match:
                stem = f'{prefix}-HSF-{match.group(1)}-'
                return {'suggestion': next_in(stem, 2), 'pattern': f'{prefix}-HSF-NNN-NN', 'note': ''}
            return {'suggestion': next_in(f'{parent.doc_number}-F', 2), 'pattern': '<parent ID>-FNN', 'note': ''}
        return {'suggestion': None, 'pattern': None,
                'note': 'HSP-750 sets no pattern for this type; the HSE Manager assigns the ID.'}

    @staticmethod
    def _clean_number(category: str, value: str) -> str:
        value = ' '.join(value.split())
        if not value:
            raise DocumentServiceError('Enter the document ID.')
        if category != DocumentCategory.EXTERNAL:
            value = value.upper()
            if not DOC_NUMBER_RE.match(value):
                raise DocumentServiceError('Document IDs use capital letters, digits and hyphens, e.g. GPS-HSP-750.')
        return value

    @staticmethod
    def _check_fields(organization_id, category: str, data: dict) -> None:
        if category == DocumentCategory.EXTERNAL:
            if not data.get('issuer', '').strip():
                raise DocumentServiceError('Record who issues the external document.')
        elif not data.get('approval_authority', '').strip():
            raise DocumentServiceError('Record who approves this document (approval authority).')
        if not data.get('audience_all', True) and not data.get('audience_job_roles'):
            raise DocumentServiceError('Choose the job roles that use this document, or make it available to all staff.')
        parent = data.get('parent')
        if parent is not None and parent.organization_id != organization_id:
            raise DocumentServiceError('Parent document not found.')

    @staticmethod
    @transaction.atomic
    def create(*, organization_id, data: dict, by, change_request: DocumentChangeRequest | None = None) -> Document:
        """Register a document and start its first draft (Rev 0, or the first recorded edition)."""
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers register documents.')
        data = dict(data)
        category = data['category']
        data['doc_number'] = DocumentService._clean_number(category, data.get('doc_number', ''))
        if not data.get('approval_authority') and category in DEFAULT_APPROVAL_AUTHORITY:
            data['approval_authority'] = DEFAULT_APPROVAL_AUTHORITY[category]
        DocumentService._check_fields(organization_id, category, data)
        if Document.objects.filter(organization_id=organization_id, doc_number=data['doc_number']).exists():
            raise DocumentServiceError(f"{data['doc_number']} is already registered; IDs are never reused.")
        if change_request is not None:
            if change_request.organization_id != organization_id or change_request.document_id:
                raise DocumentServiceError('That change request is not a request for a new document.')
            if change_request.status != ChangeRequestStatus.SUBMITTED:
                raise DocumentServiceError(f'{change_request.reference_number} has already been decided.')
        job_roles = data.pop('audience_job_roles', [])
        data.setdefault('review_period_months', DocumentService.settings_for(organization_id).review_period_months)
        document = Document.objects.create(organization_id=organization_id, created_by=by, **data)
        if not document.audience_all:
            document.audience_job_roles.set(job_roles)
        _history(document, DocumentEvent.CREATED, by, f'{document.doc_number} registered.')
        revision = DocumentService.start_revision(
            document=document, by=by, change_request=change_request,
            change_summary='Initial issue' if category in INTERNAL_CATEGORIES else '',
        )
        if change_request is not None:
            ChangeRequestService._decide(change_request, ChangeRequestStatus.ACCEPTED, by,
                                         f'Registered as {document.doc_number}.')
            change_request.document = document
            change_request.save(update_fields=['document'])
        return document

    @staticmethod
    @transaction.atomic
    def update(*, document: Document, data: dict, by) -> Document:
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers change the register.')
        if document.is_withdrawn:
            raise DocumentServiceError('The document is withdrawn.')
        data = dict(data)
        issued = document.revisions.filter(status=RevisionStatus.RELEASED).exists()
        for locked in ('doc_number', 'title', 'category'):
            if locked in data and data[locked] != getattr(document, locked) and issued:
                raise DocumentServiceError(
                    'The ID, title and type stay the same once a revision is released. '
                    'Withdraw the document and register a new one instead.'
                )
        if 'doc_number' in data:
            data['doc_number'] = DocumentService._clean_number(data.get('category', document.category), data['doc_number'])
            clash = Document.objects.filter(organization_id=document.organization_id, doc_number=data['doc_number'])
            if clash.exclude(pk=document.pk).exists():
                raise DocumentServiceError(f"{data['doc_number']} is already registered.")
        job_roles = data.pop('audience_job_roles', None)
        merged = {f: getattr(document, f) for f in ('issuer', 'approval_authority', 'audience_all', 'parent')}
        merged.update(data)
        merged['audience_job_roles'] = job_roles if job_roles is not None else list(document.audience_job_roles.all())
        DocumentService._check_fields(document.organization_id, data.get('category', document.category), merged)
        changed = [f for f, v in data.items() if getattr(document, f) != v]
        for field, value in data.items():
            setattr(document, field, value)
        document.save()
        if job_roles is not None:
            document.audience_job_roles.set([] if document.audience_all else job_roles)
            changed.append('audience')
        if changed:
            _history(document, DocumentEvent.UPDATED, by, 'Changed: ' + ', '.join(sorted(set(changed))) + '.')
        return document

    @staticmethod
    @transaction.atomic
    def start_revision(*, document: Document, by, change_request=None, change_summary: str = '',
                       change_type: str | None = None) -> DocumentRevision:
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers start revisions.')
        document = Document.objects.select_for_update().get(pk=document.pk)
        if document.is_withdrawn:
            raise DocumentServiceError('The document is withdrawn.')
        live = document.revisions.exclude(status=RevisionStatus.CANCELLED)
        open_revision = live.filter(status__in=[RevisionStatus.DRAFT, RevisionStatus.APPROVED]).first()
        if open_revision:
            raise DocumentServiceError(f'Rev {open_revision.revision_number} is already in preparation.')
        top = live.aggregate(top=Max('revision_number'))['top']
        number = 0 if top is None else top + 1
        if change_type is None:
            change_type = ChangeType.NEW if number == 0 else ChangeType.SUBSTANTIVE
        # A document written in the app carries its text into the next draft.
        previous = live.filter(content__isnull=False).order_by('-revision_number').first()
        revision = DocumentRevision.objects.create(
            organization_id=document.organization_id, document=document, revision_number=number,
            change_type=change_type, change_summary=change_summary, change_request=change_request,
            author_name='', created_by=by, content=duplicate_content(previous.content) if previous else None,
        )
        _history(document, DocumentEvent.DRAFT_STARTED, by,
                 f'Rev {number} draft started' + (f' from {change_request.reference_number}' if change_request else '') + '.',
                 revision)
        return revision

    @staticmethod
    def _open(revision: DocumentRevision, by) -> None:
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers edit drafts.')
        if revision.status != RevisionStatus.DRAFT:
            raise DocumentServiceError(
                'Only a draft can be changed. Approved and released files are fixed; return it to draft first.'
                if revision.status == RevisionStatus.APPROVED else 'Only a draft can be changed.'
            )

    @staticmethod
    @transaction.atomic
    def update_revision(*, revision: DocumentRevision, data: dict, by) -> DocumentRevision:
        DocumentService._open(revision, by)
        if revision.revision_number == 0 and data.get('change_type') not in (None, ChangeType.NEW):
            raise DocumentServiceError('Rev 0 is the first issue.')
        if revision.revision_number > 0 and data.get('change_type') == ChangeType.NEW:
            raise DocumentServiceError('Only Rev 0 is a first issue.')
        for field, value in data.items():
            setattr(revision, field, value)
        revision.save()
        return revision

    @staticmethod
    @transaction.atomic
    def upload(*, revision: DocumentRevision, kind: str, file, by) -> DocumentRevision:
        """Attach the controlled PDF (``file``) or the editable source (``source``) to a draft."""
        DocumentService._open(revision, by)
        if kind == 'file' and revision.content is not None:
            raise DocumentServiceError('This document is written in the app; its PDF is generated on approval.')
        if kind == 'file':
            digest = check_upload(file, allowed=PDF_MIME_TYPES, max_bytes=MAX_DOCUMENT_BYTES, label='The controlled copy')
            if revision.file:
                revision.file.delete(save=False)
            revision.file, revision.file_name, revision.file_size, revision.file_sha256 = file, file.name, file.size, digest
        elif kind == 'source':
            check_upload(file, allowed=SOURCE_MIME_TYPES, max_bytes=MAX_DOCUMENT_BYTES,
                         label='The source file', extensions=SOURCE_EXTENSIONS)
            if revision.source_file:
                revision.source_file.delete(save=False)
            revision.source_file, revision.source_file_name = file, file.name
        else:
            raise DocumentServiceError('Unknown file kind.')
        revision.save()
        _history(revision.document, DocumentEvent.FILE_UPLOADED, by,
                 f"{'PDF' if kind == 'file' else 'Source file'} {file.name} uploaded to Rev {revision.revision_number}.",
                 revision)
        return revision

    @staticmethod
    @transaction.atomic
    def record_approval(*, revision: DocumentRevision, data: dict, evidence, by) -> DocumentRevision:
        """Record the review and approval that happened outside the app, with evidence."""
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager records approvals.')
        document = revision.document
        if document.category not in INTERNAL_CATEGORIES:
            raise DocumentServiceError('External documents are checked, not approved; record the edition instead.')
        if revision.status != RevisionStatus.DRAFT:
            raise DocumentServiceError('Approval can be recorded only for a draft.')
        authored = revision.content is not None
        if not revision.file and not authored:
            raise DocumentServiceError('Upload the PDF that was approved first.')
        if authored and not (revision.author_name.strip() and revision.author_role.strip()):
            raise DocumentServiceError('Record who prepared the document and their role (printed in the footer).')
        if revision.revision_number > 0 and not revision.change_summary.strip():
            raise DocumentServiceError('Record the changed sections and the reason in the revision history.')
        today = timezone.localdate()
        for field, label in (('approver_name', 'approver'), ('approver_role', "approver's role"),
                             ('approved_on', 'approval date')):
            if not data.get(field):
                raise DocumentServiceError(f'Record the {label}.')
        dates = [data.get('approved_on'), data.get('technical_reviewed_on'), data.get('ohs_reviewed_on')]
        if any(d and d > today for d in dates):
            raise DocumentServiceError('Review and approval dates cannot be in the future.')
        delegation = data.get('delegation_reference', '').strip()
        authority = document.approval_authority
        if not _may_approve(authority, data['approver_role']) and not delegation:
            raise DocumentServiceError(
                f'{authority} approves this type of document. Record the delegation or approval matrix entry '
                'that allows a different approver.'
            )
        editorial = revision.change_type == ChangeType.EDITORIAL
        if editorial and not delegation:
            raise DocumentServiceError('An editorial correction needs the documented delegation that covers it.')
        temporary = document.category == DocumentCategory.TEMPORARY_INSTRUCTION
        if not (editorial or temporary):
            if not (data.get('technical_reviewer_name') and data.get('technical_reviewed_on')):
                raise DocumentServiceError('Record the technical review (who and when).')
            if not data.get('ohs_reviewed_on'):
                raise DocumentServiceError("Record the date of the HSE Manager's OHS review.")
        author = revision.author_name or (revision.author.full_name if revision.author else '')
        others = [data.get('technical_reviewer_name', ''), data['approver_name']]
        ohs_reviewer = data.get('ohs_reviewer') or by
        if data.get('ohs_reviewed_on'):
            others.append(ohs_reviewer.full_name)
        if author and all(_same_person(author, name) for name in others if name):
            raise DocumentServiceError('The author may not be the sole reviewer and approver.')
        if evidence is None:
            raise DocumentServiceError('Attach the approval evidence (signed page or the electronic approval).')
        check_upload(evidence, allowed=EVIDENCE_MIME_TYPES, max_bytes=MAX_EVIDENCE_BYTES,
                     label='The approval evidence', extensions={'.eml', '.msg'})
        for field in ('technical_reviewer_name', 'technical_reviewer_role', 'approver_name', 'approver_role'):
            setattr(revision, field, data.get(field) or '')
        for field in ('technical_reviewed_on', 'ohs_reviewed_on', 'approved_on'):
            setattr(revision, field, data.get(field))
        revision.ohs_reviewer = ohs_reviewer if data.get('ohs_reviewed_on') else None
        revision.delegation_reference = delegation
        revision.approval_evidence, revision.approval_evidence_name = evidence, evidence.name
        revision.approval_recorded_by, revision.approval_recorded_at = by, timezone.now()
        revision.status = RevisionStatus.APPROVED
        if authored:
            # The controlled PDF carries the approval, so it is generated now and then fixed.
            _store_pdf(revision)
        revision.save()
        _history(document, DocumentEvent.APPROVAL, by,
                 f"Rev {revision.revision_number} approved by {revision.approver_name} ({revision.approver_role}) "
                 f"on {revision.approved_on:%d %b %Y}.", revision)
        return revision

    @staticmethod
    @transaction.atomic
    def return_to_draft(*, revision: DocumentRevision, reason: str, by) -> DocumentRevision:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager returns an approved revision to draft.')
        if revision.status != RevisionStatus.APPROVED:
            raise DocumentServiceError('Only a revision with approval recorded can return to draft.')
        if not reason.strip():
            raise DocumentServiceError('Say why the revision is returning to draft.')
        previous = f'{revision.approver_name} ({revision.approver_role}), {revision.approved_on:%d %b %Y}'
        if revision.approval_evidence:
            revision.approval_evidence.delete(save=False)
        for field in ('technical_reviewer_name', 'technical_reviewer_role', 'approver_name', 'approver_role',
                      'delegation_reference', 'approval_evidence_name'):
            setattr(revision, field, '')
        revision.technical_reviewed_on = revision.ohs_reviewed_on = revision.approved_on = None
        revision.ohs_reviewer = revision.approval_recorded_by = revision.approval_recorded_at = None
        revision.approval_evidence = ''
        if revision.content is not None and revision.file:
            # The generated PDF printed the voided approval.
            revision.file.delete(save=False)
            revision.file, revision.file_name, revision.file_size, revision.file_sha256 = '', '', None, ''
        revision.status = RevisionStatus.DRAFT
        revision.save()
        _history(revision.document, DocumentEvent.RETURNED, by,
                 f'Rev {revision.revision_number} returned to draft; approval by {previous} voided. {reason}', revision)
        return revision

    @staticmethod
    @transaction.atomic
    def release(*, revision: DocumentRevision, effective_date: date, by, valid_until: date | None = None,
                notify: bool = True) -> DocumentRevision:
        """Publish an approved revision (or record an external edition) from its effective date."""
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager releases documents.')
        document = Document.objects.select_for_update().get(pk=revision.document_id)
        revision = DocumentRevision.objects.select_for_update().get(pk=revision.pk)
        if document.is_withdrawn:
            raise DocumentServiceError('The document is withdrawn.')
        external = document.category == DocumentCategory.EXTERNAL
        if external:
            if revision.status != RevisionStatus.DRAFT:
                raise DocumentServiceError('Only a draft edition can be recorded.')
            if not revision.edition.strip():
                raise DocumentServiceError('Record the current edition.')
            if not (revision.technical_reviewer_name and revision.technical_reviewed_on):
                raise DocumentServiceError('Record who checked the source and edition, and when.')
            if not (revision.file or document.external_url):
                raise DocumentServiceError('Upload the document or record where the current edition is kept (link).')
        else:
            if revision.status != RevisionStatus.APPROVED:
                raise DocumentServiceError('Record the approval before releasing.')
            if effective_date < revision.approved_on:
                raise DocumentServiceError('The effective date cannot be before the approval date.')
        released = document.revisions.filter(status=RevisionStatus.RELEASED)
        last = released.aggregate(last=Max('effective_date'))['last']
        if last and effective_date < last:
            raise DocumentServiceError(f'Another revision takes effect on {last:%d %b %Y}; choose that date or later.')
        if document.category == DocumentCategory.TEMPORARY_INSTRUCTION:
            if not valid_until or valid_until < effective_date:
                raise DocumentServiceError('A temporary instruction needs a validity period ending on or after its effective date.')
        elif valid_until:
            raise DocumentServiceError('Only temporary instructions have a validity period.')
        revision.status = RevisionStatus.RELEASED
        revision.effective_date, revision.valid_until = effective_date, valid_until
        revision.review_due = None if valid_until else add_months(effective_date, document.review_period_months)
        revision.released_by, revision.released_at = by, timezone.now()
        revision.save()
        label = f'Edition {revision.edition}' if external else f'Rev {revision.revision_number}'
        _history(document, DocumentEvent.RELEASED, by, f'{label} released, effective {effective_date:%d %b %Y}.', revision)

        request = revision.change_request
        if request and request.status == ChangeRequestStatus.ACCEPTED:
            request.status = ChangeRequestStatus.IMPLEMENTED
            request.save(update_fields=['status'])
            _notify([request.requested_by_id], document.organization_id, 'Your document change request was implemented',
                    f'{request.reference_number}: {document.doc_number} {label} takes effect {effective_date:%d %b %Y}.',
                    f'/documents/{document.id}')

        if notify and revision.change_type != ChangeType.EDITORIAL:
            recipients = audience_member_ids(document)
            body = (f'{document.doc_number} {document.title}: {label} takes effect {effective_date:%d %b %Y}.'
                    + (f' {revision.change_summary}' if revision.change_summary else ''))
            _notify(recipients, document.organization_id,
                    'New document issued' if revision.revision_number == 0 else 'Document revised',
                    body[:2000], f'/documents/{document.id}')
            DistributionRecord.objects.bulk_create([
                DistributionRecord(
                    organization_id=document.organization_id, revision=revision, recipient=member,
                    recipient_name=member.full_name, method=DistributionMethod.APP,
                    note='Notified on release', recorded_by=by,
                )
                for member in User.objects.filter(id__in=recipients)
            ])
        return revision

    @staticmethod
    @transaction.atomic
    def cancel(*, revision: DocumentRevision, reason: str, by) -> DocumentRevision:
        """Abandon a draft, or call back a release before it takes effect."""
        if revision.status == RevisionStatus.DRAFT:
            _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers cancel drafts.')
        else:
            _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager cancels an approved or scheduled revision.')
        today = timezone.localdate()
        if revision.status == RevisionStatus.RELEASED and revision.effective_date <= today:
            raise DocumentServiceError('This revision is already in effect; release a new revision or withdraw the document.')
        if revision.status == RevisionStatus.CANCELLED:
            raise DocumentServiceError('The revision is already cancelled.')
        if not reason.strip():
            raise DocumentServiceError('Say why the revision is cancelled.')
        if revision.controlled_copies.filter(withdrawn_on__isnull=True).exists():
            raise DocumentServiceError('Withdraw the controlled copies of this revision first.')
        revision.status = RevisionStatus.CANCELLED
        revision.cancelled_by, revision.cancelled_at, revision.cancel_reason = by, timezone.now(), reason
        revision.save()
        _history(revision.document, DocumentEvent.CANCELLED, by, f'Rev {revision.revision_number} cancelled. {reason}', revision)
        return revision

    @staticmethod
    @transaction.atomic
    def withdraw(*, document: Document, reason: str, by) -> Document:
        """The document is obsolete: no revision stays current; outstanding copies must be withdrawn."""
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager withdraws documents.')
        document = Document.objects.select_for_update().get(pk=document.pk)
        if document.is_withdrawn:
            raise DocumentServiceError('The document is already withdrawn.')
        if not reason.strip():
            raise DocumentServiceError('Record why the document is withdrawn.')
        today = timezone.localdate()
        pending = document.revisions.filter(
            Q(status__in=[RevisionStatus.DRAFT, RevisionStatus.APPROVED])
            | Q(status=RevisionStatus.RELEASED, effective_date__gt=today)
        )
        for revision in pending:
            revision.status = RevisionStatus.CANCELLED
            revision.cancelled_by, revision.cancelled_at = by, timezone.now()
            revision.cancel_reason = 'Document withdrawn.'
            revision.save()
        had_current = current_revision(document) is not None
        document.is_withdrawn, document.withdrawn_at, document.withdrawn_by = True, timezone.now(), by
        document.withdrawal_reason = reason
        document.save()
        _history(document, DocumentEvent.WITHDRAWN, by, reason)
        if had_current:
            _notify(audience_member_ids(document), document.organization_id, 'Document withdrawn',
                    f'{document.doc_number} {document.title} is withdrawn and must no longer be used. {reason}'[:2000],
                    f'/documents/{document.id}')
        return document

    @staticmethod
    @transaction.atomic
    def record_review(*, document: Document, data: dict, by) -> DocumentReview:
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers record reviews.')
        revision = current_revision(document)
        if revision is None:
            raise DocumentServiceError('Only a document with a current revision can be reviewed.')
        if data['reviewed_on'] > timezone.localdate():
            raise DocumentServiceError('The review date cannot be in the future.')
        if not data.get('reviewer_name', '').strip():
            raise DocumentServiceError('Record who reviewed the document.')
        next_due = None
        if data['outcome'] == ReviewOutcome.NO_CHANGE and not revision.valid_until:
            next_due = add_months(data['reviewed_on'], document.review_period_months)
            revision.review_due = next_due
            revision.save(update_fields=['review_due', 'updated_at'])
        elif data['outcome'] == ReviewOutcome.REVISION_REQUIRED and not data.get('note', '').strip():
            raise DocumentServiceError('Note what needs to change.')
        review = DocumentReview.objects.create(
            organization_id=document.organization_id, document=document, revision=revision,
            next_review_due=next_due, recorded_by=by, **data,
        )
        outcome = 'no change' if next_due else 'revision required'
        _history(document, DocumentEvent.REVIEWED, by,
                 f"Reviewed {review.reviewed_on:%d %b %Y} by {review.reviewer_name}: {outcome}."
                 + (f' Next review {next_due:%d %b %Y}.' if next_due else ''), revision)
        return review

    @staticmethod
    @transaction.atomic
    def issue_copy(*, document: Document, data: dict, by) -> ControlledCopy:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager authorizes controlled copies.')
        document = Document.objects.select_for_update().get(pk=document.pk)
        revision = data['revision']
        if revision.document_id != document.id:
            raise DocumentServiceError('Revision not found.')
        state = revision_states(document)[revision.id].state
        if state not in (RevisionState.CURRENT, RevisionState.SCHEDULED):
            raise DocumentServiceError('Copies are issued only of the current or a scheduled revision.')
        if not data.get('replacement_arrangement', '').strip():
            raise DocumentServiceError('Record how the copy will be replaced when the document changes.')
        number = (document.controlled_copies.aggregate(top=Max('copy_number'))['top'] or 0) + 1
        copy = ControlledCopy.objects.create(
            organization_id=document.organization_id, document=document, copy_number=number,
            authorized_by=by, **data,
        )
        _history(document, DocumentEvent.COPY_ISSUED, by,
                 f'Copy {number} ({copy.get_medium_display().lower()}) of Rev {revision.revision_number} issued to '
                 f'{copy.holder_name}.', revision)
        return copy

    @staticmethod
    @transaction.atomic
    def withdraw_copy(*, copy: ControlledCopy, note: str, by) -> ControlledCopy:
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers record copy withdrawals.')
        if copy.withdrawn_on:
            raise DocumentServiceError('The copy is already withdrawn.')
        copy.withdrawn_on, copy.withdrawn_by, copy.withdrawal_note = timezone.localdate(), by, note
        copy.save()
        _history(copy.document, DocumentEvent.COPY_WITHDRAWN, by,
                 f'Copy {copy.copy_number} withdrawn from {copy.holder_name}.' + (f' {note}' if note else ''),
                 copy.revision)
        return copy

    @staticmethod
    @transaction.atomic
    def record_distribution(*, revision: DocumentRevision, data: dict, by) -> DistributionRecord:
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers record distribution.')
        if revision.status != RevisionStatus.RELEASED:
            raise DocumentServiceError('Only released revisions are distributed.')
        recipient = data.get('recipient')
        name = data.get('recipient_name', '').strip() or (recipient.full_name if recipient else '')
        if not name:
            raise DocumentServiceError('Record who received it.')
        record = DistributionRecord.objects.create(
            organization_id=revision.organization_id, revision=revision, recipient=recipient,
            recipient_name=name, method=data['method'], note=data.get('note', ''), recorded_by=by,
        )
        _history(revision.document, DocumentEvent.DISTRIBUTED, by,
                 f'Rev {revision.revision_number} distributed to {name} ({record.get_method_display().lower()}).', revision)
        return record

    @staticmethod
    @transaction.atomic
    def save_content(*, revision: DocumentRevision, content, by) -> DocumentRevision:
        """Save the text of a draft. Starting to write in the app replaces an uploaded PDF."""
        DocumentService._open(revision, by)
        if revision.document.category == DocumentCategory.EXTERNAL:
            raise DocumentServiceError('External documents are not written in the app.')
        try:
            cleaned = clean_content(content)
        except ContentError as exc:
            raise DocumentServiceError(str(exc)) from exc
        note = ''
        if revision.content is None and revision.file:
            revision.file.delete(save=False)
            revision.file, revision.file_name, revision.file_size, revision.file_sha256 = '', '', None, ''
            note = ' The uploaded PDF was replaced by the text written in the app.'
        if cleaned == revision.content:
            return revision
        revision.content = cleaned
        revision.save()
        _history(revision.document, DocumentEvent.CONTENT_SAVED, by,
                 f'Rev {revision.revision_number} text changed.{note}', revision)
        return revision

    @staticmethod
    @transaction.atomic
    def set_logo(*, organization_id, file, by) -> DocumentControlSettings:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager changes the document logo.')
        check_upload(file, allowed=LOGO_MIME_TYPES, max_bytes=MAX_EVIDENCE_BYTES, label='The logo',
                     extensions={'.png', '.jpg', '.jpeg'})
        settings = DocumentService.settings_for(organization_id)
        if settings.logo:
            settings.logo.delete(save=False)
        settings.logo = file
        settings.updated_by = by
        settings.save()
        return settings

    @staticmethod
    @transaction.atomic
    def import_docx(*, organization_id, parsed: dict, by, overrides: dict | None = None, evidence=None,
                    source: str = 'Word') -> Document:
        """
        Register an approved document from its Word file (or, when the Word
        source is gone, its approved PDF: ``source='PDF'``): the text becomes the
        editable master, the footer gives Prepared / Reviewed / Approved and the
        effective date, the cover gives earlier revision history. The revision
        is recorded as approved and released (no notifications: it is already
        in use), and its PDF is generated in the GPS layout. The original signed
        PDF, when given, is kept as the approval evidence.
        """
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager imports approved documents.')
        overrides = {k: v for k, v in (overrides or {}).items() if v not in (None, '')}
        footer = parsed['footer']
        doc_number = DocumentService._clean_number(
            DocumentCategory.SYSTEM_PROCEDURE, overrides.get('doc_number') or parsed['doc_number'])
        if Document.objects.filter(organization_id=organization_id, doc_number=doc_number).exists():
            raise DocumentServiceError(f'{doc_number} is already registered; start a new revision instead.')
        type_text = (parsed.get('type_text') or '').upper()
        category = overrides.get('category') or next(
            (c for c, label in PRINTED_TYPE.items() if label == type_text), DocumentCategory.SYSTEM_PROCEDURE)
        title = (overrides.get('title') or title_case(parsed['title'])).strip()
        if not title:
            raise DocumentServiceError('Record the title.')
        label = footer.get('revision_label') or ''
        if not label.isdigit():
            raise DocumentServiceError('The revision number could not be read.')
        number = int(label)
        prepared, reviewed, approved = footer['prepared'], footer['reviewed'], footer['approved']
        approved_on = overrides.get('approved_on') or approved.get('date')
        effective = overrides.get('effective_date') or footer.get('effective_date')
        if not approved_on:
            raise DocumentServiceError('Record the approval date; the footer does not give one.')
        if not effective:
            raise DocumentServiceError('Record the effective date; the footer does not give one.')
        if effective < approved_on:
            raise DocumentServiceError('The effective date cannot be before the approval date.')
        if not approved.get('name') or not approved.get('role'):
            raise DocumentServiceError('The footer does not say who approved the document.')
        own_row = next((h for h in parsed['history'] if h['revision'] == revision_label(number)), None)
        summary = overrides.get('change_summary') or (own_row['description'] if own_row else '')
        if number > 0 and not summary.strip():
            raise DocumentServiceError(f'The revision history has no row for Rev {revision_label(number)}; '
                                       'record what changed.')
        if evidence is not None:
            check_upload(evidence, allowed=EVIDENCE_MIME_TYPES, max_bytes=MAX_DOCUMENT_BYTES,
                         label='The approved PDF')

        settings = DocumentService.settings_for(organization_id)
        document = Document.objects.create(
            organization_id=organization_id, doc_number=doc_number, title=title, category=category,
            owner_role=(overrides.get('owner_role') or DEFAULT_OWNER_ROLE.get(category)
                        or prepared.get('role') or 'HSE Manager'),
            approval_authority=DEFAULT_APPROVAL_AUTHORITY.get(category, approved['role']),
            review_period_months=settings.review_period_months, created_by=by,
        )
        for position, row in enumerate(parsed['history']):
            if row['revision'] == revision_label(number):
                continue
            RevisionHistoryEntry.objects.create(
                organization_id=organization_id, document=document, revision_label=row['revision'][:10],
                entry_date=row['date'], description=row['description'], prepared_by=row['prepared'][:150],
                reviewed_by=row['reviewed'][:150], approved_by=row['approved'][:150], position=position,
            )
        delegation = ''
        if not _may_approve(document.approval_authority, approved['role']):
            delegation = 'As approved on the imported document'
        revision = DocumentRevision.objects.create(
            organization_id=organization_id, document=document, revision_number=number,
            status=RevisionStatus.RELEASED, change_type=ChangeType.NEW if number == 0 else ChangeType.SUBSTANTIVE,
            change_summary=summary, author_name=prepared.get('name', ''), author_role=prepared.get('role', ''),
            prepared_on=overrides.get('prepared_on') or prepared.get('date'),
            technical_reviewer_name=reviewed.get('name', ''), technical_reviewer_role=reviewed.get('role', ''),
            technical_reviewed_on=overrides.get('reviewed_on') or reviewed.get('date'),
            approver_name=approved['name'], approver_role=approved['role'], approved_on=approved_on,
            delegation_reference=delegation, approval_recorded_by=by, approval_recorded_at=timezone.now(),
            effective_date=effective, review_due=add_months(effective, document.review_period_months),
            released_by=by, released_at=timezone.now(), content=parsed['content'], created_by=by,
        )
        if evidence is not None:
            revision.approval_evidence, revision.approval_evidence_name = evidence, evidence.name
        if not settings.logo and parsed.get('logo'):
            # The first imported document gives the cover logo (before its own PDF is produced).
            data, ext = parsed['logo']
            settings.logo.save(f'logo.{ext}', ContentFile(data), save=False)
            settings.save()
        _store_pdf(revision)
        revision.save()
        above = (f', above the required authority ({document.approval_authority})'
                 if _above_authority(document.approval_authority, approved['role']) else '')
        _history(document, DocumentEvent.IMPORTED, by,
                 f'{doc_number} Rev {revision_label(number)} imported from {source}: approved by {approved["name"]} '
                 f'({approved["role"]}{above}) on {approved_on:%d %b %Y}, effective {effective:%d %b %Y}.', revision)
        return document

# ── Change requests ─────────────────────────────────────────────────────────────

class ChangeRequestService:

    @staticmethod
    def _decide(request: DocumentChangeRequest, status: str, by, note: str) -> None:
        request.status, request.decided_by, request.decided_at, request.decision_note = status, by, timezone.now(), note
        request.save()
        verb = {ChangeRequestStatus.ACCEPTED: 'accepted', ChangeRequestStatus.DECLINED: 'declined'}[status]
        target = f'/documents/{request.document_id}' if request.document_id else '/documents/change-requests'
        _notify([request.requested_by_id], request.organization_id, f'Your document change request was {verb}',
                f'{request.reference_number}: {note}'[:2000], target)

    @staticmethod
    @transaction.atomic
    def submit(*, data: dict, by) -> DocumentChangeRequest:
        document = data.get('document')
        if document is None and not data.get('proposed_title', '').strip():
            raise DocumentServiceError('Give the proposed title of the new document.')
        if document is not None and document.organization_id != by.organization_id:
            raise DocumentServiceError('Document not found.')
        if document is not None and document.is_withdrawn:
            raise DocumentServiceError('The document is withdrawn.')
        if not data.get('description', '').strip():
            raise DocumentServiceError('Describe what should change and why.')
        request = DocumentChangeRequest.objects.create(
            organization_id=by.organization_id, requested_by=by,
            reference_number=next_reference(DocumentChangeRequest, by.organization_id, 'DCR'), **data,
        )
        managers = [
            u.id for u in User.objects.filter(organization_id=by.organization_id, is_active=True)
            if u.id != by.id and u.has_capability(Capability.OHS_MANAGE) and u.role != 'super_admin'
        ]
        subject = document.doc_number if document else f'new document “{request.proposed_title}”'
        _notify(managers, by.organization_id, 'Document change request',
                f'{request.reference_number} from {by.full_name}: {subject}.', '/documents/change-requests')
        return request

    @staticmethod
    @transaction.atomic
    def accept(*, request: DocumentChangeRequest, by, note: str = '') -> DocumentChangeRequest:
        """Accept a change to an existing document: its next draft starts from the request."""
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager decides change requests.')
        if request.status != ChangeRequestStatus.SUBMITTED:
            raise DocumentServiceError(f'{request.reference_number} has already been decided.')
        if request.document is None:
            raise DocumentServiceError('Register the new document from this request; that accepts it.')
        revision = DocumentService.start_revision(
            document=request.document, by=by, change_request=request, change_summary=request.description,
        )
        ChangeRequestService._decide(request, ChangeRequestStatus.ACCEPTED, by,
                                     note or f'Rev {revision.revision_number} draft started.')
        return request

    @staticmethod
    @transaction.atomic
    def decline(*, request: DocumentChangeRequest, by, reason: str) -> DocumentChangeRequest:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager decides change requests.')
        if request.status != ChangeRequestStatus.SUBMITTED:
            raise DocumentServiceError(f'{request.reference_number} has already been decided.')
        if not reason.strip():
            raise DocumentServiceError('Give a reason; it is shown to the requester.')
        ChangeRequestService._decide(request, ChangeRequestStatus.DECLINED, by, reason)
        return request


# ── Attention ───────────────────────────────────────────────────────────────────

def attention(organization_id, today: date | None = None) -> dict:
    """Counts for the document controller's attention list."""
    today = today or timezone.localdate()
    soon = today + timedelta(days=REVIEW_DUE_SOON_DAYS)
    documents = list(
        Document.objects.filter(organization_id=organization_id).prefetch_related('revisions', 'controlled_copies')
    )
    counts = dict(reviews_due=0, reviews_overdue=0, awaiting_release=0, scheduled=0, drafts=0,
                  expired_temporary=0, copies_to_replace=0)
    for document in documents:
        revisions = list(document.revisions.all())
        states = revision_states(document, revisions, today)
        for r in revisions:
            state = states[r.id].state
            if state == RevisionState.CURRENT and r.review_due and r.review_due <= soon:
                counts['reviews_due'] += 1
                counts['reviews_overdue'] += r.review_due < today
            counts['awaiting_release'] += state == RevisionState.APPROVED
            counts['scheduled'] += state == RevisionState.SCHEDULED
            counts['drafts'] += state == RevisionState.DRAFT
            counts['expired_temporary'] += state == RevisionState.EXPIRED
        counts['copies_to_replace'] += sum(
            1 for c in document.controlled_copies.all()
            if not c.withdrawn_on and states.get(c.revision_id, RevisionInfo('')).state
            not in (RevisionState.CURRENT, RevisionState.SCHEDULED)
        )
    counts['change_requests'] = DocumentChangeRequest.objects.filter(
        organization_id=organization_id, status=ChangeRequestStatus.SUBMITTED,
    ).count()
    counts['records_due_disposal'] = Record.objects.filter(
        organization_id=organization_id, disposed_at__isnull=True, retain_until__lt=today,
    ).count()
    return counts


# ── Records and retention ───────────────────────────────────────────────────────

class RecordService:

    @staticmethod
    @transaction.atomic
    def save_class(*, organization_id, data: dict, by, record_class: RecordClass | None = None) -> RecordClass:
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager maintains the retention schedule.')
        for field, label in (('name', 'record class'), ('owner_role', 'owner'), ('storage_location', 'storage location'),
                             ('retention_rule', 'retention period'), ('disposal_method', 'disposal method')):
            value = data.get(field, getattr(record_class, field, ''))
            if not str(value or '').strip():
                raise DocumentServiceError(f'Record the {label}.')
        if record_class is None:
            return RecordClass.objects.create(organization_id=organization_id, created_by=by, **data)
        for field, value in data.items():
            setattr(record_class, field, value)
        record_class.save()
        return record_class

    @staticmethod
    def _add_file(record: Record, file, by, corrects=None, note: str = '') -> RecordFile:
        digest = check_upload(file, allowed=RECORD_MIME_TYPES, max_bytes=MAX_RECORD_BYTES, label='The record file')
        return RecordFile.objects.create(
            organization_id=record.organization_id, record=record, file=file, file_name=file.name,
            content_type=file.content_type, size=file.size, sha256=digest, corrects=corrects,
            correction_note=note, uploaded_by=by,
        )

    @staticmethod
    @transaction.atomic
    def create(*, organization_id, data: dict, file, by) -> Record:
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers file records.')
        record_class = data['record_class']
        if not record_class.is_active:
            raise DocumentServiceError('That record class is no longer in use.')
        form = data.get('form')
        if form is not None and form.category != DocumentCategory.FORM:
            raise DocumentServiceError('Link the record to the form it was made on.')
        if data['record_date'] > timezone.localdate():
            raise DocumentServiceError('The record date cannot be in the future.')
        if file is None:
            raise DocumentServiceError('Attach the record.')
        months = record_class.retention_months
        record = Record.objects.create(
            organization_id=organization_id, created_by=by,
            reference_number=next_reference(Record, organization_id, 'REC'),
            retain_until=add_months(data['record_date'], months) if months else None, **data,
        )
        RecordService._add_file(record, file, by)
        return record

    @staticmethod
    @transaction.atomic
    def correct(*, record: Record, corrects: RecordFile, file, note: str, by) -> RecordFile:
        """Add a corrected file. The original stays, marked as corrected, with who and when."""
        _require(by, Capability.DOCUMENTS_MAINTAIN, 'Only document controllers correct records.')
        if record.disposed_at:
            raise DocumentServiceError('The record has been disposed of.')
        if corrects.record_id != record.id:
            raise DocumentServiceError('File not found.')
        if not note.strip():
            raise DocumentServiceError('Say what was corrected.')
        return RecordService._add_file(record, file, by, corrects=corrects, note=note)

    @staticmethod
    @transaction.atomic
    def dispose(*, record: Record, authorized_by: str, note: str, by) -> Record:
        """
        Secure destruction after the retention period, with the owner's
        authorization. The files are deleted; this entry stays as the log.
        """
        _require(by, Capability.OHS_MANAGE, 'Only the HSE Manager records disposal.')
        if record.disposed_at:
            raise DocumentServiceError('The record has already been disposed of.')
        today = timezone.localdate()
        if record.retain_until and record.retain_until >= today:
            raise DocumentServiceError(f'Keep this record until {record.retain_until:%d %b %Y}.')
        if not record.retain_until and not note.strip():
            raise DocumentServiceError('The retention period is event-based: record why it has ended.')
        if not authorized_by.strip():
            raise DocumentServiceError("Record the record owner's authorization.")
        for f in record.files.all():
            if f.file:
                f.file.delete(save=False)
                f.save(update_fields=['file'])
        record.disposed_at, record.disposed_by = timezone.now(), by
        record.disposal_authorized_by, record.disposal_note = authorized_by, note
        record.save()
        return record
