"""
HIRA register rules (GPS-HSP-612).

- Only the HSE Manager (ohs.manage) changes the HIRA; registers.view reads it.
- Master IDs (GPS-HIRA-001 …) are permanent and never reused; an entry
  carried over from the Rev02 register keeps its earlier ID (HO-001 …) as
  previous_ref. The "Source reference" is kept as the location/activity code.
- Scores run 1–5, both or neither; a missing score is "not scored", never 0.
- Ratings and bands come from the organization's matrix (shared with the risk
  & opportunity register) and are never stored.
- The residual effect is not lowered without a stated basis: controls usually
  reduce likelihood, not the credible harm (§6).
- Residual ratings are indicative until the existing controls are verified;
  changing the residual scores clears that verification (§6).
- A High residual risk cannot be accepted; acceptance with interim controls
  needs those controls stated (§7). Acceptance records who and when.
- Every change writes a ContextEvent (register 'hira').
"""
import re
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from apps.context.constants import EventKind, Register
from apps.context.models import ContextEvent
from apps.context.services import (
    ContextServiceError, _check_pair, _plain, matrix, require_manager,
)
from .constants import HIRA_REVIEW_INTERVAL_DAYS, MASTER_PREFIX, REVIEW_DUE_SOON_DAYS, Acceptance, ValidationStatus
from .models import Hazard, HazardAssessment, HiraReview, ValidationAction

HAZARD_FIELDS = [
    'ref', 'previous_ref', 'assessment', 'position', 'category', 'source_area', 'source_ref', 'activity', 'hazard', 'hazardous_event', 'causes', 'consequences',
    'persons_exposed', 'initial_probability', 'initial_effect', 'preventive_controls', 'protective_controls',
    'residual_probability', 'residual_effect', 'severity_basis', 'further_controls', 'responsible_function',
    'review_status', 'original_source', 'acceptance', 'acceptance_note', 'owner', 'review_due',
]
VALIDATION_FIELDS = ['number', 'area', 'action', 'owner', 'status', 'note']

# HSP-612 §11: what each HIRA record states. Shown as "to complete", never blocking.
REQUIRED_DETAIL = [('persons_exposed', 'persons exposed'), ('owner', 'owner'), ('review_due', 'review date')]


def live_hazards(organization_id):
    return Hazard.objects.filter(organization_id=organization_id, is_deleted=False)


def missing_detail(h: Hazard) -> list[str]:
    missing = [label for field, label in REQUIRED_DETAIL
               if (h.owner_id is None if field == 'owner' else getattr(h, field) in (None, ''))]
    if h.initial_probability is None:
        missing.append('initial rating')
    if h.residual_probability is None:
        missing.append('residual rating')
    elif not h.acceptance:
        missing.append('acceptance decision')
    return missing


def incomplete_q() -> Q:
    return (Q(persons_exposed='') | Q(owner__isnull=True) | Q(review_due__isnull=True)
            | Q(initial_probability__isnull=True) | Q(residual_probability__isnull=True)
            | Q(residual_probability__isnull=False, acceptance=''))


def band_code(lookup, p, e) -> str | None:
    return lookup[(p, e)].code if p and e else None


def initials(title: str) -> str:
    words = [w for w in re.split(r'[\s\-/&]+', title) if w and w.upper() not in ('OH', 'S', 'OHS', 'OH&S', 'AND')]
    return (''.join(w[0] for w in words[:3]).upper() or 'HZ')[:4]


# ── Assessments ─────────────────────────────────────────────────────────────────

@transaction.atomic
def save_assessment(*, organization_id, data: dict, by, assessment: HazardAssessment | None = None) -> HazardAssessment:
    require_manager(by)
    title = str(data.get('title', assessment.title if assessment else '')).strip()
    if not title:
        raise ContextServiceError('Name the assessment area.')
    code = str(data.get('code') or (assessment.code if assessment else '') or initials(title)).strip().upper()
    if not re.fullmatch(r'[A-Z]{1,8}', code):
        raise ContextServiceError('The code is 1–8 letters, e.g. HO.')
    clash = HazardAssessment.objects.filter(organization_id=organization_id, code=code, is_deleted=False)
    if assessment:
        clash = clash.exclude(pk=assessment.pk)
    if clash.exists():
        raise ContextServiceError(f'{code} is already used by another assessment area.')
    if assessment is None:
        last = HazardAssessment.objects.filter(organization_id=organization_id).aggregate(m=Max('position'))['m']
        assessment = HazardAssessment(organization_id=organization_id, created_by=by, position=(last or 0) + 1)
    assessment.title, assessment.code = title, code
    if 'note' in data:
        assessment.note = data['note']
    assessment.save()
    return assessment


@transaction.atomic
def retire_assessment(assessment: HazardAssessment, *, by) -> None:
    """An area no longer in the register; only once it has no live entries."""
    require_manager(by)
    if assessment.hazards.filter(is_deleted=False).exists():
        raise ContextServiceError(f'{assessment.code} {assessment.title} still has entries; move or delete them first.')
    assessment.is_deleted = True
    assessment.save(update_fields=['is_deleted', 'updated_at'])


# ── Hazards ─────────────────────────────────────────────────────────────────────

def uses_master_ids(organization_id) -> bool:
    return Hazard.objects.filter(organization_id=organization_id, ref__startswith=f'{MASTER_PREFIX}-').exists()


def next_ref(organization_id, code: str) -> str:
    """Next free entry ID; deleted rows keep theirs, so IDs are never reused.

    Once the register uses master IDs, every new entry takes the next GPS-HIRA number, whatever its area.
    """
    if uses_master_ids(organization_id):
        code = MASTER_PREFIX
    pattern = re.compile(rf'^{re.escape(code)}-(\d+)$')
    numbers = [int(m.group(1)) for ref in Hazard.objects.filter(organization_id=organization_id,
                                                                 ref__startswith=f'{code}-').values_list('ref', flat=True)
               if (m := pattern.match(ref))]
    return f'{code}-{(max(numbers) + 1 if numbers else 1):03d}'


def _snapshot(h: Hazard) -> dict:
    return {f: _plain(getattr(h, f)) for f in HAZARD_FIELDS}


def _validate(h: Hazard, organization_id, lookup):
    if not h.hazard.strip():
        raise ContextServiceError('Name the hazard.')
    if h.assessment.organization_id != organization_id or h.assessment.is_deleted:
        raise ContextServiceError('Choose an assessment area of this organization.')
    _check_pair(h.initial_probability, h.initial_effect, 'Initial')
    _check_pair(h.residual_probability, h.residual_effect, 'Residual')
    if (h.initial_effect and h.residual_effect and h.residual_effect < h.initial_effect
            and not h.severity_basis.strip()):
        raise ContextServiceError('State why the residual effect is lower than the initial effect: controls usually '
                                  'reduce likelihood, not the credible harm (HSP-612 §6).')
    if h.acceptance:
        if h.residual_probability is None:
            raise ContextServiceError('Rate the residual risk before deciding on acceptance.')
        band = lookup[(h.residual_probability, h.residual_effect)]
        if band.tone == 'high' and h.acceptance != Acceptance.NOT_ACCEPTED:
            raise ContextServiceError(f'A {band.label} residual risk cannot be accepted: work must not start or continue '
                                      'until controls reduce it (HSP-612 §7).')
        if h.acceptance == Acceptance.CONDITIONAL and not h.acceptance_note.strip():
            raise ContextServiceError('State the interim controls the acceptance depends on.')
    h.ref = (h.ref or '').strip().upper()
    if live_hazards(organization_id).filter(ref=h.ref).exclude(pk=h.pk).exists():
        raise ContextServiceError(f'{h.ref} is already in the HIRA.')


@transaction.atomic
def save_hazard(*, organization_id, data: dict, by, hazard: Hazard | None = None, batch=None, note: str = '') -> Hazard:
    require_manager(by)
    unknown = set(data) - set(HAZARD_FIELDS)
    if unknown:
        raise ContextServiceError(f"Unknown fields: {', '.join(sorted(unknown))}.")
    creating = hazard is None
    before = {} if creating else _snapshot(hazard)
    if creating:
        hazard = Hazard(organization_id=organization_id, created_by=by)
    for field, value in data.items():
        text = Hazard._meta.get_field(field).get_internal_type() in ('CharField', 'TextField')
        setattr(hazard, field, '' if value is None and text else value)
    if hazard.assessment_id is None:
        raise ContextServiceError('Choose the assessment area.')
    if creating and not (hazard.ref or '').strip():
        hazard.ref = next_ref(organization_id, hazard.assessment.code)
    if creating and not data.get('position'):
        last = Hazard.objects.filter(assessment=hazard.assessment).aggregate(m=Max('position'))['m']
        hazard.position = (last or 0) + 1
    lookup = matrix(organization_id)
    _validate(hazard, organization_id, lookup)
    if not creating and [before['residual_probability'], before['residual_effect']] != \
            [hazard.residual_probability, hazard.residual_effect] and hazard.controls_verified_on:
        # A changed residual rating is no longer the one the verification supported.
        hazard.controls_verified_on, hazard.controls_verified_by, hazard.verification_evidence = None, None, ''
    if hazard.acceptance and (creating or before['acceptance'] != hazard.acceptance
                              or before['acceptance_note'] != hazard.acceptance_note):
        hazard.accepted_by, hazard.accepted_on = by, timezone.localdate()
    elif not hazard.acceptance:
        hazard.accepted_by = hazard.accepted_on = None
    hazard.updated_by = by
    hazard.save()
    after = _snapshot(hazard)
    changes = {f: [before.get(f), after[f]] for f in HAZARD_FIELDS
               if before.get(f) != after[f] and not (creating and after[f] in (None, '', False, 0))}
    if creating or changes:
        kind = EventKind.IMPORTED if batch else (EventKind.CREATED if creating else EventKind.UPDATED)
        ContextEvent.objects.create(organization_id=organization_id, register=Register.HIRA, entry_id=hazard.pk,
                                    ref=hazard.ref, kind=kind, changes=changes, import_batch=batch, actor=by, note=note)
    return hazard


@transaction.atomic
def delete_hazard(hazard: Hazard, *, by) -> None:
    require_manager(by)
    hazard.is_deleted, hazard.deleted_at, hazard.deleted_by = True, timezone.now(), by
    hazard.save(update_fields=['is_deleted', 'deleted_at', 'deleted_by'])
    ContextEvent.objects.create(organization_id=hazard.organization_id, register=Register.HIRA, entry_id=hazard.pk,
                                ref=hazard.ref, kind=EventKind.DELETED, actor=by)


@transaction.atomic
def verify_controls(*, hazard: Hazard, evidence: str, verified_on: date, by) -> Hazard:
    """Existing controls checked in practice: the residual rating is no longer only indicative."""
    require_manager(by)
    if hazard.residual_probability is None:
        raise ContextServiceError('Rate the residual risk before verifying the controls it relies on.')
    if not evidence.strip():
        raise ContextServiceError('Record the evidence: records, inspections or observed site practice.')
    if verified_on > timezone.localdate():
        raise ContextServiceError('The verification date is in the future.')
    hazard.controls_verified_on, hazard.controls_verified_by = verified_on, by
    hazard.verification_evidence = evidence.strip()
    hazard.save(update_fields=['controls_verified_on', 'controls_verified_by', 'verification_evidence', 'updated_at'])
    ContextEvent.objects.create(organization_id=hazard.organization_id, register=Register.HIRA, entry_id=hazard.pk,
                                ref=hazard.ref, kind=EventKind.RESIDUAL, note=evidence.strip(), actor=by,
                                changes={'controls verified': [None, verified_on.isoformat()]})
    return hazard


# ── Validation actions ─────────────────────────────────────────────────────────

def _validation_snapshot(v: ValidationAction) -> dict:
    return {f: _plain(getattr(v, f)) for f in VALIDATION_FIELDS}


@transaction.atomic
def save_validation(*, organization_id, data: dict, by, action: ValidationAction | None = None, batch=None,
                    note: str = '') -> ValidationAction:
    """A validation action (VALIDATION ACTIONS sheet); every change is in the HIRA history."""
    require_manager(by)
    unknown = set(data) - set(VALIDATION_FIELDS)
    if unknown:
        raise ContextServiceError(f"Unknown fields: {', '.join(sorted(unknown))}.")
    creating = action is None
    before = {} if creating else _validation_snapshot(action)
    if creating:
        action = ValidationAction(organization_id=organization_id)
    for field, value in data.items():
        setattr(action, field, '' if value is None else value)
    action.number = str(action.number or '').strip()
    if not action.number:
        last = [int(n) for n in ValidationAction.objects.filter(organization_id=organization_id)
                .values_list('number', flat=True) if str(n).isdigit()]
        action.number = f'{(max(last) + 1 if last else 1):02d}'
    if not action.action.strip():
        raise ContextServiceError('State the validation action.')
    if action.status not in ValidationStatus.values:
        raise ContextServiceError('Choose a status: pending, in progress, deferred or done.')
    # Done needs evidence written when it is marked done: a note already there (e.g. the workbook's caveat) is not it.
    if action.status == ValidationStatus.DONE and (not action.note.strip() or (
            before.get('status') not in (None, ValidationStatus.DONE) and action.note.strip() == (before.get('note') or '').strip())):
        raise ContextServiceError('Record what was verified, and the evidence, when marking it done.')
    clash = ValidationAction.objects.filter(organization_id=organization_id, number=action.number).exclude(pk=action.pk)
    if clash.exists():
        raise ContextServiceError(f'Validation action {action.number} already exists.')
    action.updated_by = by
    action.save()
    after = _validation_snapshot(action)
    changes = {f: [before.get(f), after[f]] for f in VALIDATION_FIELDS
               if before.get(f) != after[f] and not (creating and after[f] in (None, ''))}
    if creating or changes:
        kind = EventKind.IMPORTED if batch else (EventKind.CREATED if creating else EventKind.UPDATED)
        ContextEvent.objects.create(organization_id=organization_id, register=Register.HIRA, entry_id=action.pk,
                                    ref=f'Validation {action.number}', kind=kind, changes=changes,
                                    import_batch=batch, actor=by, note=note)
    return action


# ── Six-monthly review and attention ───────────────────────────────────────────

@transaction.atomic
def save_review(*, organization_id, data: dict, by) -> HiraReview:
    require_manager(by)
    held_on = data.get('held_on')
    if not held_on:
        raise ContextServiceError('Give the date of the review.')
    if held_on > timezone.localdate():
        raise ContextServiceError('Record a review once it has been held.')
    if not str(data.get('reviewers') or '').strip():
        raise ContextServiceError('Record who reviewed the HIRA (HSE and process owners).')
    if not data.get('next_review_due'):
        data['next_review_due'] = held_on + timedelta(days=HIRA_REVIEW_INTERVAL_DAYS)
    return HiraReview.objects.create(organization_id=organization_id, recorded_by=by, **data)


def attention(organization_id, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    lookup = matrix(organization_id)
    hazards = list(live_hazards(organization_id).only('initial_probability', 'residual_probability',
                                                      'residual_effect', 'acceptance', 'review_due'))
    high_codes = {b.code for b in lookup.values() if b.tone == 'high'}
    latest = HiraReview.objects.filter(organization_id=organization_id).aggregate(due=Max('next_review_due'))['due']
    return {
        'hazards': len(hazards),
        'unscored': sum(1 for h in hazards if h.initial_probability is None or h.residual_probability is None),
        'high_residual': sum(1 for h in hazards if band_code(lookup, h.residual_probability, h.residual_effect) in high_codes),
        'awaiting_acceptance': sum(1 for h in hazards if h.residual_probability is not None and not h.acceptance),
        'reviews_due': sum(1 for h in hazards if h.review_due and h.review_due <= today + timedelta(days=REVIEW_DUE_SOON_DAYS)),
        'hira_review_due': bool(hazards and (latest is None or latest <= today + timedelta(days=REVIEW_DUE_SOON_DAYS))),
        'hira_review_next': latest.isoformat() if latest else None,
        'validation_open': ValidationAction.objects.filter(organization_id=organization_id)
        .exclude(status=ValidationStatus.DONE).count(),
    }
