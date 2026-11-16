"""
Context registers (GPS-HSP-400) and the risk and opportunity register (GPS-HSP-610).

Rules:
- Only the HSE Manager (ohs.manage) changes the registers; members with
  registers.view read them.
- Refs are permanent and never reused (deleted rows keep theirs). Issues use
  INT-/EXT-, interested parties IP-I-/IP-E-, and a risk entry takes its
  source's ref (RO-nn when it has no source).
- Ratings come from the organization's matrix cell, never from a score
  threshold, and are never stored.
- A forecast rating after actions is a prediction; a verified residual rating
  needs a quarterly effectiveness review on record and a stated basis
  (HSP-610 §7). An entry is closed only after its latest quarterly review
  found the actions effective (HSP-610 §10).
- Deferring or declining an opportunity needs a reason (HSP-610 §8).
- Every change writes a ContextEvent with the fields changed.
"""
import re
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from apps.accounts.capabilities import Capability
from apps.core.models import Department
from .constants import (
    CONTEXT_REVIEW_INTERVAL_DAYS, DEFAULT_BANDS, ISSUE_PREFIX, PARTY_PREFIX, REVIEW_DUE_SOON_DAYS,
    STANDALONE_RISK_PREFIX, Effectiveness, EntryStatus, EventKind, OpportunityDecision, Register, Scope,
    default_band,
)
from .models import (
    ContextEvent, ContextIssue, ContextReview, InterestedParty, ManagementSystemScope, MatrixCell,
    QuarterlyReview, RiskBand, RiskOrOpportunity,
)


class ContextServiceError(Exception):
    """A rule of HSP-400 / HSP-610 prevents the change."""


class ContextPermissionError(ContextServiceError):
    pass


def require_manager(user) -> None:
    if not user.has_capability(Capability.OHS_MANAGE):
        raise ContextPermissionError('Only the HSE Manager changes the context registers.')


REGISTER_OF = {ContextIssue: Register.ISSUES, InterestedParty: Register.PARTIES, RiskOrOpportunity: Register.RISKS}

# Fields a member can set, per register (also the fields history tracks).
ISSUE_FIELDS = ['ref', 'scope', 'swot', 'recorded_on', 'description', 'effect_on_ohsms', 'action', 'expected_result',
                'status', 'lead_department', 'supporting_departments', 'responsibility_note', 'source_evidence',
                'affected_process', 'owner', 'monitoring_method', 'review_due']
PARTY_FIELDS = ['ref', 'scope', 'name', 'needs_expectations', 'related_issues', 'risk_or_opportunity',
                'legal_requirements', 'legal_verified', 'other_requirements', 'priority', 'source', 'applicability',
                'disposition', 'owner', 'monitoring_method', 'review_due']
RISK_FIELDS = ['ref', 'source_issue', 'source_party', 'risk', 'probability', 'effect', 'risk_actions',
               'predicted_probability', 'predicted_effect', 'opportunity', 'opportunity_actions',
               'opportunity_priority', 'opportunity_decision', 'decision_reason', 'lead_department',
               'supporting_departments', 'responsibility_note', 'last_reviewed', 'comments', 'performance_criteria',
               'expected_results', 'evidence_reference', 'ineffectiveness_action', 'status', 'owner',
               'monitoring_method', 'review_due']
FIELDS = {ContextIssue: ISSUE_FIELDS, InterestedParty: PARTY_FIELDS, RiskOrOpportunity: RISK_FIELDS}

# HSP-400 §5 (issues) and §7 (parties): what each entry must state. Blank after
# an import until HSE completes it; shown as "incomplete", never blocking.
REQUIRED_DETAIL = {
    ContextIssue: [('source_evidence', 'source or evidence'), ('affected_process', 'affected process'),
                   ('owner', 'owner'), ('monitoring_method', 'monitoring method'), ('review_due', 'review date')],
    InterestedParty: [('source', 'source'), ('applicability', 'applicability'), ('owner', 'owner'),
                      ('monitoring_method', 'monitoring method'), ('disposition', 'disposition'),
                      ('review_due', 'review date')],
    RiskOrOpportunity: [('owner', 'owner'), ('review_due', 'review date')],
}


def missing_detail(entry) -> list[str]:
    missing = []
    for field, label in REQUIRED_DETAIL[type(entry)]:
        if field == 'owner':
            if entry.owner_id is None:
                missing.append(label)
        elif getattr(entry, field) in (None, ''):
            missing.append(label)
    if isinstance(entry, RiskOrOpportunity):
        if entry.risk.strip() and (entry.probability is None or entry.effect is None):
            missing.append('risk rating')
        if entry.opportunity.strip() and not entry.opportunity_priority:
            missing.append('opportunity priority')
    return missing


def incomplete_q(model) -> Q:
    q = Q()
    for field, _ in REQUIRED_DETAIL[model]:
        q |= Q(**{f'{field}__isnull': True}) if field in ('owner', 'review_due') else Q(**{field: ''})
    if model is RiskOrOpportunity:
        q |= (~Q(risk='') & (Q(probability__isnull=True) | Q(effect__isnull=True)))
        q |= (~Q(opportunity='') & Q(opportunity_priority=''))
    return q


def live(model, organization_id):
    return model.objects.filter(organization_id=organization_id, is_deleted=False)


# ── Matrix ──────────────────────────────────────────────────────────────────────

def bands(organization_id) -> list[RiskBand]:
    """The organization's bands, created from the GPS defaults on first use."""
    existing = list(RiskBand.objects.filter(organization_id=organization_id))
    if existing:
        return existing
    with transaction.atomic():
        created = {code: RiskBand.objects.create(organization_id=organization_id, code=code, label=label, tone=tone,
                                                 guidance=guidance, rank=i)
                   for i, (code, label, tone, guidance) in enumerate(DEFAULT_BANDS)}
        MatrixCell.objects.bulk_create([
            MatrixCell(organization_id=organization_id, probability=p, effect=e, band=created[default_band(p, e)])
            for p in range(1, 6) for e in range(1, 6)
        ])
    return list(created.values())


def matrix(organization_id) -> dict[tuple[int, int], RiskBand]:
    bands(organization_id)
    return {(c.probability, c.effect): c.band
            for c in MatrixCell.objects.filter(organization_id=organization_id).select_related('band')}


def rating(lookup: dict, probability, effect) -> dict | None:
    if probability is None or effect is None:
        return None
    band = lookup[(probability, effect)]
    return {'probability': probability, 'effect': effect, 'score': probability * effect,
            'band': band.code, 'label': band.label, 'tone': band.tone}


@transaction.atomic
def save_matrix(*, organization_id, cells: list[dict], by) -> None:
    """Re-band cells. Ratings everywhere follow at once, since they are never stored."""
    require_manager(by)
    by_code = {b.code: b for b in bands(organization_id)}
    current = {(c.probability, c.effect): c for c in MatrixCell.objects.filter(organization_id=organization_id)}
    changes = {}
    for cell in cells:
        key = (int(cell['probability']), int(cell['effect']))
        if key not in current:
            raise ContextServiceError('Probability and effect run from 1 to 5.')
        band = by_code.get(cell['band'])
        if band is None:
            raise ContextServiceError(f"Unknown band: {cell['band']}.")
        if current[key].band_id != band.id:
            changes[f'P{key[0]}×E{key[1]}'] = [current[key].band.label, band.label]
            current[key].band = band
            current[key].save(update_fields=['band'])
    if changes:
        ContextEvent.objects.create(organization_id=organization_id, register=Register.RISKS,
                                    entry_id=organization_id, ref='MATRIX', kind=EventKind.UPDATED,
                                    changes=changes, actor=by, note='Matrix cells re-banded')


def _check_score(value, label):
    if value is not None and not (1 <= value <= 5):
        raise ContextServiceError(f'{label} runs from 1 to 5.')


def _check_pair(p, e, label):
    _check_score(p, f'{label} probability')
    _check_score(e, f'{label} likely effect')
    if (p is None) != (e is None):
        raise ContextServiceError(f'Give both probability and likely effect for the {label.lower()} rating, or neither.')


# ── Departments ─────────────────────────────────────────────────────────────────

def parse_responsibility(text: str) -> list[tuple[str, bool]]:
    """'Operations (Lead); HSE; Finance / Stores' → [('Operations', True), ('HSE', False), …]."""
    parts = []
    for raw in re.split(r'[;\n]', text or ''):
        name = raw.strip().rstrip('.')
        if not name:
            continue
        lead = bool(re.search(r'\(\s*lead\s*\)', name, re.I))
        name = re.sub(r'\(\s*lead\s*\)', '', name, flags=re.I).strip()
        if name:
            parts.append((name, lead))
    if parts and not any(lead for _, lead in parts):
        parts[0] = (parts[0][0], True)
    return parts


def department_index(organization_id) -> dict[str, Department]:
    return {d.name.strip().lower(): d for d in Department.objects.filter(organization_id=organization_id)}


def resolve_responsibility(organization_id, text: str, create_missing: bool = False, created: set | None = None):
    """(lead, supporting, unmatched names) for a responsibility cell; new department names go in ``created``."""
    index = department_index(organization_id)
    lead, supporting, unmatched = None, [], []
    for name, is_lead in parse_responsibility(text):
        dept = index.get(name.lower())
        if dept is None and create_missing:
            dept = Department.objects.create(organization_id=organization_id, name=name)
            index[name.lower()] = dept
            if created is not None:
                created.add(name)
        if dept is None:
            unmatched.append(f'{name} (Lead)' if is_lead else name)
        elif is_lead and lead is None:
            lead = dept
        elif dept not in supporting:
            supporting.append(dept)
    return lead, supporting, unmatched


# ── Saving entries ──────────────────────────────────────────────────────────────

def _plain(value):
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, 'pk'):
        return str(value)
    return value


def _snapshot(entry, fields) -> dict:
    snap = {}
    for f in fields:
        if f == 'supporting_departments':
            snap[f] = sorted(d.name for d in entry.supporting_departments.all()) if entry.pk else []
        else:
            snap[f] = _plain(getattr(entry, f))
    return snap


def next_ref(model, organization_id, prefix: str) -> str:
    """Next free ref for a prefix. Deleted rows keep their refs, so numbers are never reused."""
    pattern = re.compile(rf'^{re.escape(prefix)}-(\d+)$')
    numbers = [int(m.group(1)) for ref in model.objects.filter(organization_id=organization_id,
                                                                ref__startswith=f'{prefix}-').values_list('ref', flat=True)
               if (m := pattern.match(ref))]
    return f'{prefix}-{(max(numbers) + 1 if numbers else 1):02d}'


def _validate(model, entry, organization_id):
    if model is ContextIssue:
        if not entry.description.strip():
            raise ContextServiceError('Describe the issue: the actual condition.')
        if entry.scope not in Scope.values:
            raise ContextServiceError('Say whether the issue is internal or external.')
    elif model is InterestedParty:
        if not entry.name.strip():
            raise ContextServiceError('Name the interested party.')
        if entry.scope not in Scope.values:
            raise ContextServiceError('Say whether the party is internal or external.')
    else:
        if not (entry.risk.strip() or entry.opportunity.strip()):
            raise ContextServiceError('Record a risk, an opportunity, or both.')
        if entry.source_issue_id and entry.source_party_id:
            raise ContextServiceError('An entry comes from one issue or one interested party, not both.')
        source = entry.source_issue or entry.source_party
        if source is not None and source.is_deleted:
            raise ContextServiceError(f'{source.ref} has been deleted from its register.')
        _check_pair(entry.probability, entry.effect, 'Current')
        _check_pair(entry.predicted_probability, entry.predicted_effect, 'Predicted')
        if entry.opportunity_decision in (OpportunityDecision.DEFER, OpportunityDecision.DECLINE) \
                and not entry.decision_reason.strip():
            raise ContextServiceError('Give the reason for deferring or declining the opportunity.')
        if entry.status == EntryStatus.CLOSED:
            latest = entry.quarterly_reviews.first() if entry.pk else None
            if latest is None or latest.rating != Effectiveness.EFFECTIVE:
                raise ContextServiceError(
                    'Close only after effectiveness is verified: the latest quarterly review must find the actions effective.')
    entry.ref = (entry.ref or '').strip().upper()
    if not entry.ref:
        raise ContextServiceError('Give the entry a ref.')
    clash = live(model, organization_id).filter(ref=entry.ref).exclude(pk=entry.pk).exists()
    if clash:
        raise ContextServiceError(f'{entry.ref} is already in the register.')


def _default_ref(model, entry, organization_id) -> str:
    if model is ContextIssue:
        return next_ref(model, organization_id, ISSUE_PREFIX[entry.scope])
    if model is InterestedParty:
        return next_ref(model, organization_id, PARTY_PREFIX[entry.scope])
    source = entry.source_issue or entry.source_party
    return source.ref if source else next_ref(model, organization_id, STANDALONE_RISK_PREFIX)


class RegisterService:

    @staticmethod
    @transaction.atomic
    def save(model, *, organization_id, data: dict, by, entry=None, batch=None, note: str = ''):
        """Create or update a register row; writes the history entry. ``data`` holds model values."""
        require_manager(by)
        fields = FIELDS[model]
        unknown = set(data) - set(fields)
        if unknown:
            raise ContextServiceError(f"Unknown fields: {', '.join(sorted(unknown))}.")
        creating = entry is None
        before = {} if creating else _snapshot(entry, fields)
        if creating:
            entry = model(organization_id=organization_id, created_by=by)
        supporting = data.pop('supporting_departments', None)
        for field, value in data.items():
            setattr(entry, field, '' if value is None and _is_text(model, field) else value)
        if creating and not (entry.ref or '').strip():
            if model is not RiskOrOpportunity and entry.scope not in Scope.values:
                raise ContextServiceError('Say whether the entry is internal or external.')
            entry.ref = _default_ref(model, entry, organization_id)
        _validate(model, entry, organization_id)
        entry.updated_by = by
        entry.save()
        if supporting is not None:
            entry.supporting_departments.set(supporting)
        after = _snapshot(entry, fields)
        changes = {f: [before.get(f), after[f]] for f in fields if before.get(f) != after[f] and not
                   (creating and after[f] in (None, '', [], False))}
        if creating or changes:
            kind = EventKind.IMPORTED if batch else (EventKind.CREATED if creating else EventKind.UPDATED)
            ContextEvent.objects.create(organization_id=organization_id, register=REGISTER_OF[model],
                                        entry_id=entry.pk, ref=entry.ref, kind=kind, changes=changes,
                                        import_batch=batch, actor=by, note=note)
        return entry

    @staticmethod
    @transaction.atomic
    def delete(entry, *, by) -> None:
        require_manager(by)
        if isinstance(entry, (ContextIssue, InterestedParty)) and entry.risks.filter(is_deleted=False).exists():
            raise ContextServiceError(f'{entry.ref} has a risk & opportunity entry; delete that first.')
        entry.is_deleted, entry.deleted_at, entry.deleted_by = True, timezone.now(), by
        entry.save(update_fields=['is_deleted', 'deleted_at', 'deleted_by'])
        ContextEvent.objects.create(organization_id=entry.organization_id, register=REGISTER_OF[type(entry)],
                                    entry_id=entry.pk, ref=entry.ref, kind=EventKind.DELETED, actor=by)


def _is_text(model, field) -> bool:
    return model._meta.get_field(field).get_internal_type() in ('CharField', 'TextField')


# ── Effectiveness and residual risk (HSP-610 §7, §10) ──────────────────────────

def current_quarter(today: date) -> tuple[int, int]:
    return today.year, (today.month - 1) // 3 + 1


def last_completed_quarter(today: date) -> tuple[int, int]:
    year, q = current_quarter(today)
    return (year - 1, 4) if q == 1 else (year, q - 1)


def quarter_end(year: int, quarter: int) -> date:
    return date(year + (quarter == 4), 1 if quarter == 4 else quarter * 3 + 1, 1) - timedelta(days=1)


@transaction.atomic
def record_quarter(*, entry: RiskOrOpportunity, year: int, quarter: int, rating: str, evidence: str,
                   reviewed_on: date | None, by, batch=None) -> QuarterlyReview:
    require_manager(by)
    if quarter not in (1, 2, 3, 4):
        raise ContextServiceError('The quarter is 1 to 4.')
    if rating not in Effectiveness.values:
        raise ContextServiceError('Rate the actions effective, partially effective or not effective.')
    today = timezone.localdate()
    if (year, quarter) > current_quarter(today):
        raise ContextServiceError('That quarter has not started.')
    if reviewed_on and reviewed_on > today:
        raise ContextServiceError('The review date is in the future.')
    if rating != Effectiveness.EFFECTIVE and not batch and not (evidence.strip() or entry.ineffectiveness_action.strip()):
        raise ContextServiceError('Record what was found, or the action required for ineffectiveness.')
    review = QuarterlyReview.objects.filter(entry=entry, year=year, quarter=quarter).first()
    before = review.rating if review else None
    if review is None:
        review = QuarterlyReview(organization_id=entry.organization_id, entry=entry, year=year, quarter=quarter)
    review.rating, review.evidence, review.reviewed_on, review.reviewed_by = rating, evidence.strip(), reviewed_on, by
    review.save()
    if before != rating:
        ContextEvent.objects.create(organization_id=entry.organization_id, register=Register.RISKS,
                                    entry_id=entry.pk, ref=entry.ref, kind=EventKind.QUARTER,
                                    changes={f'Q{quarter} {year}': [Effectiveness(before).label if before else None,
                                                                     Effectiveness(rating).label]},
                                    import_batch=batch, actor=by)
    return review


@transaction.atomic
def record_residual(*, entry: RiskOrOpportunity, probability: int, effect: int, basis: str,
                    assessed_on: date, by) -> RiskOrOpportunity:
    require_manager(by)
    _check_pair(probability, effect, 'Residual')
    if probability is None:
        raise ContextServiceError('Give the residual probability and likely effect.')
    if not entry.quarterly_reviews.exists():
        raise ContextServiceError('Verify residual risk only after a quarterly effectiveness review is on record.')
    if not basis.strip():
        raise ContextServiceError('State the implementation and effectiveness evidence the rating rests on.')
    if assessed_on > timezone.localdate():
        raise ContextServiceError('The assessment date is in the future.')
    before = [entry.residual_probability, entry.residual_effect]
    entry.residual_probability, entry.residual_effect = probability, effect
    entry.residual_basis, entry.residual_assessed_on, entry.residual_assessed_by = basis.strip(), assessed_on, by
    entry.save()
    ContextEvent.objects.create(organization_id=entry.organization_id, register=Register.RISKS, entry_id=entry.pk,
                                ref=entry.ref, kind=EventKind.RESIDUAL,
                                changes={'residual': [before, [probability, effect]]}, note=basis.strip(), actor=by)
    return entry


# ── Context review and scope (HSP-400 §5, §6.1, §9, §10) ───────────────────────

@transaction.atomic
def save_review(*, organization_id, data: dict, by) -> ContextReview:
    require_manager(by)
    held_on = data.get('held_on')
    if not held_on:
        raise ContextServiceError('Give the date of the review.')
    if held_on > timezone.localdate():
        raise ContextServiceError('Record a review once it has been held.')
    for field, label in (('participants', 'who took part'), ('worker_input', 'how workers contributed')):
        if not str(data.get(field) or '').strip():
            raise ContextServiceError(f'Record {label}.')
    if data.get('climate_relevant') is not None and not str(data.get('climate_reasons') or '').strip():
        raise ContextServiceError('Give the reasons for the climate relevance decision.')
    data.setdefault('next_review_due', None)
    if not data['next_review_due']:
        data['next_review_due'] = held_on + timedelta(days=CONTEXT_REVIEW_INTERVAL_DAYS)
    return ContextReview.objects.create(organization_id=organization_id, recorded_by=by, **data)


@transaction.atomic
def save_scope(*, organization_id, data: dict, by) -> ManagementSystemScope:
    require_manager(by)
    if not str(data.get('scope_statement') or '').strip():
        raise ContextServiceError('Write the scope statement.')
    approved_on = data.get('approved_on')
    if approved_on and approved_on > timezone.localdate():
        raise ContextServiceError('The approval date is in the future.')
    if approved_on and not str(data.get('approved_by_name') or '').strip():
        raise ContextServiceError('Name who approved the scope (normally the Managing Director).')
    scope, _ = ManagementSystemScope.objects.update_or_create(
        organization_id=organization_id, defaults={**data, 'updated_by': by},
    )
    return scope


# ── Attention ───────────────────────────────────────────────────────────────────

def attention(organization_id, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    soon = today + timedelta(days=REVIEW_DUE_SOON_DAYS)
    due = overdue = incomplete = 0
    for model in (ContextIssue, InterestedParty, RiskOrOpportunity):
        rows = live(model, organization_id)
        if model is not InterestedParty:
            rows = rows.filter(status=EntryStatus.OPEN)
        due += rows.filter(review_due__lte=soon).count()
        overdue += rows.filter(review_due__lt=today).count()
        incomplete += rows.filter(incomplete_q(model)).count()
    year, quarter = last_completed_quarter(today)
    open_risks = live(RiskOrOpportunity, organization_id).filter(
        status=EntryStatus.OPEN, created_at__date__lte=quarter_end(year, quarter),
    )
    quarter_reviews_due = open_risks.exclude(quarterly_reviews__year=year, quarterly_reviews__quarter=quarter).count()
    latest = ContextReview.objects.filter(organization_id=organization_id).aggregate(due=Max('next_review_due'))['due']
    has_entries = live(ContextIssue, organization_id).exists()
    return {
        'reviews_due': due, 'reviews_overdue': overdue, 'incomplete': incomplete,
        'quarter_reviews_due': quarter_reviews_due, 'quarter': f'Q{quarter} {year}',
        'context_review_due': bool(has_entries and (latest is None or latest <= soon)),
        'context_review_next': latest.isoformat() if latest else None,
    }
