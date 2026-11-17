"""
Legal and other requirements rules (GPS-HSP-613).

- Only the HSE Manager (ohs.manage) changes the register; registers.view reads it.
- IDs are permanent and never reused: GPS-LR-001 (legal), OR-001 (other),
  LAW01 (sources), REN-001 (renewals), APR-001 (decisions).
- A legal obligation names its instrument; an other requirement its party.
- Conditional and not-applicable decisions need the reason recorded.
- Compliance is concluded only by a dated evaluation by a named person; a blank
  or unverified field is never treated as compliant. Compliant needs the
  evidence examined and a validated applicable obligation; a gap needs the
  finding. Evaluations are never edited: the history keeps every conclusion.
- Renewal status follows the workbook's formula (not assessed, date missing,
  expired, due ≤30 / ≤60 days, current) and is never stored.
- Every change writes a ContextEvent (register 'legal').
"""
import re
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from apps.context.constants import EventKind, Register
from apps.context.models import ContextEvent
from apps.context.services import ContextServiceError, _plain, require_manager
from .constants import (
    APPLICABLE, EVALUATION_INTERVAL_DAYS, GAP_STATUSES, QUARTERLY_INTERVAL_DAYS, REASON_REQUIRED, RENEWAL_WARN_DAYS,
    REVIEW_DUE_SOON_DAYS, Applicability, ComplianceStatus, Kind, ReviewKind,
)
from .models import Decision, Evaluation, LegalReview, LegalSource, Renewal, Requirement

REQUIREMENT_FIELDS = [
    'ref', 'kind', 'position', 'source', 'party', 'source_type', 'theme', 'clause', 'requirement', 'trigger', 'sites',
    'accountable', 'supporting', 'proposed_applicability', 'applicability', 'applicability_reason',
    'required_evidence', 'cadence', 'regulator', 'document_version', 'priority', 'caution', 'source_url',
    'action_refs', 'owner', 'monitoring_method', 'review_due',
]
SOURCE_FIELDS = ['code', 'title', 'citation', 'topic', 'status', 'note', 'legacy_location', 'url', 'verification',
                 'checked_on', 'superseded_by', 'position']
RENEWAL_FIELDS = ['ref', 'requirement', 'document_type', 'holder', 'asset', 'required', 'number', 'issue_date',
                  'expiry_date', 'internal_review_by', 'accountable', 'evidence_location', 'action_refs', 'notes',
                  'position']
DECISION_FIELDS = ['ref', 'requirement_refs', 'question', 'evidence_required', 'proposed', 'outcome', 'reviewer',
                   'decided_on', 'reference', 'follow_up', 'position']
EVALUATION_FIELDS = ['status', 'evaluated_on', 'evidence_examined', 'coverage', 'finding', 'improvement',
                     'evidence_reference', 'next_review']

PREFIX = {Kind.LEGAL: 'GPS-LR', Kind.OTHER: 'OR'}
UNVERIFIED_CLAUSE = re.compile(r'verify|pending|to identify|confirm', re.I)


def live(model, organization_id):
    return model.objects.filter(organization_id=organization_id, is_deleted=False)


def missing_detail(r: Requirement) -> list[str]:
    """What HSP-613 asks each entry to state that is still open. Shown, never blocking."""
    missing = []
    if r.kind == Kind.LEGAL and (not r.clause.strip() or UNVERIFIED_CLAUSE.search(r.clause)):
        missing.append('exact clause')
    if r.applicability == Applicability.TO_VALIDATE:
        missing.append('applicability decision')
    elif r.applicability in REASON_REQUIRED and not r.applicability_reason.strip():
        missing.append('applicability reason')
    if r.status == ComplianceStatus.NOT_ASSESSED and r.applicability != Applicability.NOT_APPLICABLE:
        missing.append('compliance evaluation')
    if not r.accountable.strip() and r.owner_id is None:
        missing.append('accountable owner')
    if r.review_due is None and r.applicability != Applicability.NOT_APPLICABLE:
        missing.append('next review')
    return missing


def incomplete_q() -> Q:
    return (Q(applicability=Applicability.TO_VALIDATE) | Q(status=ComplianceStatus.NOT_ASSESSED)
            | Q(review_due__isnull=True) | Q(kind=Kind.LEGAL, clause='')
            | Q(kind=Kind.LEGAL, clause__iregex=UNVERIFIED_CLAUSE.pattern))


def renewal_status(r: Renewal, today: date | None = None) -> tuple[str, str, int | None]:
    """(code, workbook label, days to expiry), exactly as the 06 sheet's formula."""
    today = today or timezone.localdate()
    days = (r.expiry_date - today).days if r.expiry_date else None
    if not r.required.strip():
        return 'not_assessed', 'NOT ASSESSED', days
    if days is None:
        return 'date_missing', 'DATE MISSING', None
    if days < 0:
        return 'expired', 'EXPIRED', days
    if days <= RENEWAL_WARN_DAYS[1]:
        return 'due_30', 'DUE ≤30 DAYS', days
    if days <= RENEWAL_WARN_DAYS[0]:
        return 'due_60', 'DUE ≤60 DAYS', days
    return 'current', 'CURRENT', days


def parse_refs(text: str) -> list[str]:
    """'GPS-LR-005, GPS-LR-013' or 'GPS-LR-029 to GPS-LR-032' → the refs, ranges expanded."""
    refs = []
    for part in re.split(r'[,;/]|\band\b', text or ''):
        part = part.strip().upper()
        m = re.match(r'^([A-Z]+(?:-[A-Z]+)*)-(\d+)\s*(?:TO|–|-)\s*(?:\1-)?(\d+)$', part)
        if m:
            width = len(m.group(2))
            refs += [f'{m.group(1)}-{n:0{width}d}' for n in range(int(m.group(2)), int(m.group(3)) + 1)]
        else:
            refs += re.findall(r'\b(?:GPS-LR|OR)-\d+\b', part)
    return list(dict.fromkeys(refs))


def _next(model, organization_id, prefix: str, field='ref', width=3) -> str:
    """Next free ID; deleted rows keep theirs, so IDs are never reused."""
    pattern = re.compile(rf'^{re.escape(prefix)}-?(\d+)$')
    numbers = [int(m.group(1)) for v in model.objects.filter(organization_id=organization_id)
               .filter(**{f'{field}__startswith': prefix}).values_list(field, flat=True) if (m := pattern.match(v))]
    sep = '' if prefix == 'LAW' else '-'
    return f'{prefix}{sep}{(max(numbers) + 1 if numbers else 1):0{width}d}'


def _log(organization_id, entry, ref, kind, by, changes=None, batch=None, note=''):
    ContextEvent.objects.create(organization_id=organization_id, register=Register.LEGAL, entry_id=entry.pk, ref=ref,
                                kind=kind, changes=changes or {}, import_batch=batch, actor=by, note=note)


def _save(*, model, fields, organization_id, data, by, instance, ref_field, validate, batch=None, note='',
          event_kind=None, defaults=None):
    """Set fields, validate, save and write the history row for any register record."""
    require_manager(by)
    unknown = set(data) - set(fields)
    if unknown:
        raise ContextServiceError(f"Unknown fields: {', '.join(sorted(unknown))}.")
    creating = instance is None
    snap = lambda obj: {f: _plain(getattr(obj, f)) for f in fields if f != 'requirements'}  # noqa: E731
    before = {} if creating else snap(instance)
    if creating:
        instance = model(organization_id=organization_id, created_by=by, **(defaults or {}))
    for f, value in data.items():
        internal = model._meta.get_field(f).get_internal_type()
        if value is None and internal in ('CharField', 'TextField', 'URLField'):
            value = ''
        setattr(instance, f, value.strip() if isinstance(value, str) and internal == 'CharField' else value)
    validate(instance, creating)
    if creating and not data.get('position'):
        last = model.objects.filter(organization_id=organization_id).aggregate(m=Max('position'))['m']
        instance.position = (last or 0) + 1
    instance.updated_by = by
    instance.save()
    after = snap(instance)
    changes = {f: [before.get(f), after[f]] for f in after
               if before.get(f) != after[f] and f != 'position' and not (creating and after[f] in (None, '', False, 0))}
    if creating or changes:
        kind = event_kind or (EventKind.IMPORTED if batch else EventKind.CREATED if creating else EventKind.UPDATED)
        _log(organization_id, instance, getattr(instance, ref_field), kind, by, changes, batch, note)
    return instance


def _unique(model, organization_id, field, value, instance, what):
    if not value:
        raise ContextServiceError(f'Give the {what} ID.')
    if live(model, organization_id).filter(**{field: value}).exclude(pk=instance.pk).exists():
        raise ContextServiceError(f'{value} is already in the register.')


def _same_org(obj, organization_id, what):
    if obj is not None and (obj.organization_id != organization_id or getattr(obj, 'is_deleted', False)):
        raise ContextServiceError(f'Choose a {what} of this organization.')


# ── Sources ──────────────────────────────────────────────────────────────────────

@transaction.atomic
def save_source(*, organization_id, data: dict, by, source: LegalSource | None = None, batch=None, note=''):
    def validate(s, creating):
        s.code = (s.code or (_next(LegalSource, organization_id, 'LAW', 'code', 2) if creating else '')).upper()
        if not s.title.strip():
            raise ContextServiceError('Name the legislation or instrument.')
        _unique(LegalSource, organization_id, 'code', s.code, s, 'source')
        _same_org(s.superseded_by, organization_id, 'source')
        if s.superseded_by_id and s.superseded_by_id == s.pk:
            raise ContextServiceError('A source cannot supersede itself.')
    return _save(model=LegalSource, fields=SOURCE_FIELDS, organization_id=organization_id, data=data, by=by,
                 instance=source, ref_field='code', validate=validate, batch=batch, note=note)


@transaction.atomic
def delete_source(source: LegalSource, *, by):
    require_manager(by)
    if live(Requirement, source.organization_id).filter(source=source).exists():
        raise ContextServiceError(f'{source.code} still has obligations. Mark it superseded instead; the history is kept.')
    source.is_deleted = True
    source.save(update_fields=['is_deleted', 'updated_at'])
    _log(source.organization_id, source, source.code, EventKind.DELETED, by)


# ── Requirements ─────────────────────────────────────────────────────────────────

def next_ref(organization_id, kind: str) -> str:
    return _next(Requirement, organization_id, PREFIX[kind])


def _validate_requirement(organization_id):
    def validate(r: Requirement, creating):
        if creating and not (r.ref or '').strip():
            r.ref = next_ref(organization_id, r.kind)
        r.ref = r.ref.strip().upper()
        if not r.requirement.strip():
            raise ContextServiceError('State the obligation or requirement.')
        if r.kind == Kind.LEGAL and r.source_id is None:
            raise ContextServiceError('Choose the legal instrument this obligation comes from.')
        if r.kind == Kind.OTHER and not r.party.strip():
            raise ContextServiceError('Name the source or party of the requirement (client, policy, standard).')
        _same_org(r.source, organization_id, 'legal source')
        if r.applicability in REASON_REQUIRED and not r.applicability_reason.strip():
            raise ContextServiceError(f'Record why the obligation is {r.get_applicability_display().lower()}: '
                                      'the trigger, boundary or rationale (HSP-613).')
        _unique(Requirement, organization_id, 'ref', r.ref, r, 'entry')
    return validate


@transaction.atomic
def save_requirement(*, organization_id, data: dict, by, requirement: Requirement | None = None, batch=None,
                     note='', event_kind=None) -> Requirement:
    return _save(model=Requirement, fields=REQUIREMENT_FIELDS, organization_id=organization_id, data=data, by=by,
                 instance=requirement, ref_field='ref', validate=_validate_requirement(organization_id), batch=batch,
                 note=note, event_kind=event_kind)


@transaction.atomic
def delete_requirement(r: Requirement, *, by) -> None:
    require_manager(by)
    r.is_deleted, r.deleted_at, r.deleted_by = True, timezone.now(), by
    r.save(update_fields=['is_deleted', 'deleted_at', 'deleted_by'])
    _log(r.organization_id, r, r.ref, EventKind.DELETED, by)


# ── Evaluations ──────────────────────────────────────────────────────────────────

def _evaluation_number(organization_id, year: int) -> str:
    prefix = f'CE-{year}-'
    last = (Evaluation.objects.filter(organization_id=organization_id, number__startswith=prefix)
            .order_by('-number').values_list('number', flat=True).first())
    return f'{prefix}{(int(last.rsplit("-", 1)[1]) + 1 if last else 1):04d}'


@transaction.atomic
def record_evaluation(*, requirement: Requirement, data: dict, by, batch=None, from_import=False,
                      evaluator_name='') -> Evaluation:
    """A dated conclusion with evidence. The requirement shows the latest; earlier ones are kept."""
    require_manager(by)
    status, on = data.get('status'), data.get('evaluated_on')
    text = {k: str(data.get(k) or '').strip() for k in ('evidence_examined', 'coverage', 'finding', 'improvement',
                                                        'evidence_reference')}
    if status not in ComplianceStatus.values or status == ComplianceStatus.NOT_ASSESSED:
        raise ContextServiceError('Choose the conclusion: compliant, partially compliant, noncompliant or not applicable.')
    if not on:
        raise ContextServiceError('Give the date of the evaluation.')
    if on > timezone.localdate():
        raise ContextServiceError('The evaluation date is in the future.')
    label = ComplianceStatus(status).label.lower()
    if status == ComplianceStatus.NOT_APPLICABLE:
        if requirement.applicability != Applicability.NOT_APPLICABLE:
            raise ContextServiceError('Record the applicability decision (not applicable, with the reason) before '
                                      'concluding not applicable.')
    elif status == ComplianceStatus.COMPLIANT:
        if requirement.applicability not in APPLICABLE:
            raise ContextServiceError('Validate the applicability (direct, conditional or client / contractual) before '
                                      'concluding compliant.')
        if not (text['evidence_examined'] or text['evidence_reference']):
            raise ContextServiceError('Record the evidence examined: a blank or unverified field is never treated as '
                                      'compliant (HSP-613).')
    if status in GAP_STATUSES and not text['finding']:
        raise ContextServiceError(f'Describe the gap behind "{label}": what is not met, where.')
    evaluation = Evaluation.objects.create(
        organization_id=requirement.organization_id, requirement=requirement, status=status, evaluated_on=on,
        evaluator=by, evaluator_name=evaluator_name, from_import=from_import,
        number=_evaluation_number(requirement.organization_id, on.year),
        next_review=data.get('next_review') or (
            None if status == ComplianceStatus.NOT_APPLICABLE else on + timedelta(days=EVALUATION_INTERVAL_DAYS)),
        **text)
    latest = requirement.evaluations.order_by('-evaluated_on', '-created_at').first()
    before = [requirement.status, _plain(requirement.last_assessed)]
    if latest.pk == evaluation.pk:
        requirement.status, requirement.last_assessed = status, on
        requirement.evidence_reference = text['evidence_reference'] or text['evidence_examined'][:500]
        requirement.evidence_verified_by = evaluator_name or by.full_name
        requirement.review_due = evaluation.next_review
        requirement.updated_by = by
        requirement.save()
    _log(requirement.organization_id, requirement, requirement.ref, EventKind.EVALUATED, by,
         {'compliance status': [before[0], requirement.status], 'last assessed': [before[1], _plain(on)]},
         batch, f'{evaluation.number}: {ComplianceStatus(status).label}. {text["finding"]}'.strip())
    return evaluation


# ── Renewals, decisions, reviews ─────────────────────────────────────────────────

@transaction.atomic
def save_renewal(*, organization_id, data: dict, by, renewal: Renewal | None = None, batch=None, note=''):
    def validate(r, creating):
        if creating and not (r.ref or '').strip():
            r.ref = _next(Renewal, organization_id, 'REN')
        r.ref = r.ref.upper()
        if not r.document_type.strip():
            raise ContextServiceError('Name the document or approval (fire certificate, roadworthiness …).')
        if r.issue_date and r.expiry_date and r.expiry_date < r.issue_date:
            raise ContextServiceError('The expiry date is before the issue date.')
        _same_org(r.requirement, organization_id, 'requirement')
        _unique(Renewal, organization_id, 'ref', r.ref, r, 'renewal')
    return _save(model=Renewal, fields=RENEWAL_FIELDS, organization_id=organization_id, data=data, by=by,
                 instance=renewal, ref_field='ref', validate=validate, batch=batch, note=note)


@transaction.atomic
def save_decision(*, organization_id, data: dict, by, decision: Decision | None = None, batch=None, note=''):
    def validate(d, creating):
        if creating and not (d.ref or '').strip():
            d.ref = _next(Decision, organization_id, 'APR')
        d.ref = d.ref.upper()
        if not d.question.strip():
            raise ContextServiceError('State the applicability question.')
        if d.outcome.strip() and not d.decided_on:
            raise ContextServiceError('Give the date the outcome was decided.')
        if d.decided_on and d.decided_on > timezone.localdate():
            raise ContextServiceError('The decision date is in the future.')
        _unique(Decision, organization_id, 'ref', d.ref, d, 'decision')
    decision = _save(model=Decision, fields=DECISION_FIELDS, organization_id=organization_id, data=data, by=by,
                     instance=decision, ref_field='ref', validate=validate, batch=batch, note=note)
    refs = parse_refs(decision.requirement_refs)
    decision.requirements.set(live(Requirement, organization_id).filter(ref__in=refs))
    return decision


@transaction.atomic
def delete_record(obj, *, by):
    """Soft delete of a renewal or decision."""
    require_manager(by)
    obj.is_deleted = True
    obj.save(update_fields=['is_deleted', 'updated_at'])
    _log(obj.organization_id, obj, obj.ref, EventKind.DELETED, by)


@transaction.atomic
def save_review(*, organization_id, data: dict, by) -> LegalReview:
    require_manager(by)
    kind, held_on = data.get('kind'), data.get('held_on')
    if kind not in ReviewKind.values:
        raise ContextServiceError('Choose the quarterly check or the six-monthly evaluation.')
    if not held_on:
        raise ContextServiceError('Give the date it was held.')
    if held_on > timezone.localdate():
        raise ContextServiceError('Record a review once it has been held.')
    if not str(data.get('participants') or '').strip():
        raise ContextServiceError('Record who took part (HSE and process owners).')
    if not data.get('next_due'):
        days = QUARTERLY_INTERVAL_DAYS if kind == ReviewKind.QUARTERLY else EVALUATION_INTERVAL_DAYS
        data['next_due'] = held_on + timedelta(days=days)
    return LegalReview.objects.create(organization_id=organization_id, recorded_by=by, **data)


def attention(organization_id, today: date | None = None) -> dict:
    from apps.corrective_actions.constants import CAStatus
    from apps.corrective_actions.models import CorrectiveAction
    today = today or timezone.localdate()
    soon = today + timedelta(days=REVIEW_DUE_SOON_DAYS)
    reqs = list(live(Requirement, organization_id).only('kind', 'applicability', 'status', 'review_due'))
    renewals = [renewal_status(r, today)[0] for r in live(Renewal, organization_id)]
    due = {k: LegalReview.objects.filter(organization_id=organization_id, kind=k).aggregate(d=Max('next_due'))['d']
           for k in ReviewKind.values}
    in_scope = [r for r in reqs if r.applicability != Applicability.NOT_APPLICABLE]
    return {
        'requirements': len(reqs),
        'legal': sum(1 for r in reqs if r.kind == Kind.LEGAL),
        'other': sum(1 for r in reqs if r.kind == Kind.OTHER),
        'compliant': sum(1 for r in reqs if r.status == ComplianceStatus.COMPLIANT),
        'not_assessed': sum(1 for r in in_scope if r.status == ComplianceStatus.NOT_ASSESSED),
        'to_validate': sum(1 for r in reqs if r.applicability == Applicability.TO_VALIDATE),
        'gaps': sum(1 for r in reqs if r.status in GAP_STATUSES),
        'evaluations_due': sum(1 for r in in_scope if r.review_due and r.review_due <= soon),
        'renewals_expired': renewals.count('expired'),
        'renewals_due': renewals.count('due_30') + renewals.count('due_60'),
        'renewals_date_missing': renewals.count('date_missing'),
        'open_actions': CorrectiveAction.objects.filter(
            organization_id=organization_id, is_deleted=False, source_legal_review__isnull=False,
        ).exclude(status=CAStatus.CLOSED).count(),
        'quarterly_due': bool(reqs and (due['quarterly'] is None or due['quarterly'] <= soon)),
        'quarterly_next': _plain(due['quarterly']),
        'evaluation_due': bool(reqs and (due['evaluation'] is None or due['evaluation'] <= soon)),
        'evaluation_next': _plain(due['evaluation']),
    }
