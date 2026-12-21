"""
Objectives register rules (ISO 45001 clause 6.2; GPS-HSF-620).

- Only the HSE Manager (ohs.manage) changes the register; registers.view reads it.
- An objective's number is permanent within its year and never reused.
- An indicator's assessment follows the workbook's formula and is never stored:
  no target → not scored; no actual → insufficient evidence; else achieved to
  date / not achieved. HSE can override it only with a reason.
- A missing figure is missing, never 0. Correcting a figure or score keeps the
  earlier value in the history.
- The PI figure is suggested from the PI tracker (accepted PIs, each member up
  to their own monthly target). HSE confirms it; another value needs a note.
- Once top management's approval is recorded, the plan is locked: changing an
  objective, target, weight or step wording needs a reason. Figures, progress
  and scores stay open until the year is closed. A closed year is read-only.
- Every change writes a ContextEvent (register 'objectives').
"""
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.context.constants import EventKind, Register
from apps.context.models import ContextEvent
from apps.context.services import ContextServiceError, _plain as _context_plain, require_manager
from .constants import (
    DOCUMENT_NUMBER, FINAL_ASSESSMENTS, MAX_SCORE, MONTHS, PERIODS, QUARTERS, SCORES, STEP_DONE, Assessment, Layout,
    Result, Rule, Source, YearStatus,
)
from .models import Indicator, Measurement, Objective, ObjectiveYear, ProgrammeStep, QuarterScore

# Plan fields are what top management approves; they lock on approval.
OBJECTIVE_PLAN = ['title', 'short_title', 'present_status', 'target', 'time_frame', 'derived_from', 'legal_refs',
                  'programme', 'responsibility', 'budget', 'criteria', 'expected_results', 'weight', 'overall_target',
                  'monitoring_frequency', 'smart_assessment']
OBJECTIVE_OPEN = ['remark', 'evidence_reference', 'assessment', 'evaluation', 'evidence_to_retrieve', 'review_owner',
                  'result', 'follow_up', 'successor', 'risk_or_opportunity', 'owner']
OBJECTIVE_FIELDS = OBJECTIVE_PLAN + OBJECTIVE_OPEN
INDICATOR_PLAN = ['name', 'target', 'unit', 'rule', 'source', 'reference_label']
INDICATOR_FIELDS = INDICATOR_PLAN + ['period_note', 'evidence_source', 'notes', 'override', 'override_reason']
STEP_PLAN = ['action', 'timing', 'due_date', 'responsible']
STEP_FIELDS = STEP_PLAN + ['status', 'progress', 'evidence']
YEAR_FIELDS = ['document_number', 'revision', 'prepared_by', 'checked_by', 'approver', 'reporting_note']


def _plain(value):
    """JSON-ready value for the history; 10 and 10.00 are the same weight."""
    return format(value.normalize(), 'f') if isinstance(value, Decimal) else _context_plain(value)


def live(model, organization_id):
    return model.objects.filter(organization_id=organization_id, is_deleted=False)


def _log(entry_id, organization_id, ref, kind, by, changes=None, batch=None, note=''):
    ContextEvent.objects.create(organization_id=organization_id, register=Register.OBJECTIVES, entry_id=entry_id,
                                ref=ref, kind=kind, changes=changes or {}, import_batch=batch, actor=by, note=note)


def _log_objective(objective, kind, by, changes=None, batch=None, note=''):
    _log(objective.pk, objective.organization_id, objective.ref, kind, by, changes, batch, note)


def _open_year(year: ObjectiveYear) -> ObjectiveYear:
    """The year, locked for this write, refused when closed."""
    year = ObjectiveYear.objects.select_for_update().get(pk=year.pk)
    if year.status == YearStatus.CLOSED:
        raise ContextServiceError(f'The {year.year} register is closed and can only be read.')
    return year


def _check_lock(year, plan_changed, reason, batch, unlocked):
    """An approved plan changes only with a reason, and never through an import."""
    if year.status != YearStatus.APPROVED or unlocked or not plan_changed:
        return
    if batch is not None:
        raise ContextServiceError(f'The {year.year} plan is approved. Change {plan_changed} in the app, with a reason.')
    if not (reason or '').strip():
        raise ContextServiceError(f'The {year.year} plan is approved. Give the reason for changing {plan_changed}.')


def _set(instance, data, fields):
    """Apply data and return (before, after) for the fields, as plain values."""
    unknown = set(data) - set(fields)
    if unknown:
        raise ContextServiceError(f"Unknown fields: {', '.join(sorted(unknown))}.")
    before = {f: _plain(getattr(instance, f)) for f in fields}
    for f, value in data.items():
        kind = instance._meta.get_field(f).get_internal_type()
        if kind in ('CharField', 'TextField'):
            value = (value or '').strip()
        setattr(instance, f, value)
    return before


def _changes(instance, before, creating):
    after = {f: _plain(getattr(instance, f)) for f in before}
    return {f: [None if creating else before[f], after[f]] for f in before
            if (after[f] not in (None, '') if creating else before[f] != after[f])}


def _names(fields) -> str:
    return ', '.join(f.replace('_', ' ') for f in fields)


# ── Years ────────────────────────────────────────────────────────────────────────

@transaction.atomic
def create_year(*, organization_id, year: int, by, layout=Layout.REGISTER, batch=None, **data) -> ObjectiveYear:
    require_manager(by)
    if not 2000 <= year <= 2100:
        raise ContextServiceError('Give the year as four digits.')
    if ObjectiveYear.objects.filter(organization_id=organization_id, year=year).exists():
        raise ContextServiceError(f'There is already a {year} register.')
    data.setdefault('document_number', DOCUMENT_NUMBER)
    entry = ObjectiveYear.objects.create(organization_id=organization_id, year=year, layout=layout, created_by=by, **data)
    _log(entry.pk, organization_id, str(year), EventKind.IMPORTED if batch else EventKind.CREATED, by, batch=batch)
    return entry


@transaction.atomic
def update_year(year: ObjectiveYear, *, data: dict, by, batch=None) -> ObjectiveYear:
    require_manager(by)
    year = _open_year(year)
    before = _set(year, data, YEAR_FIELDS)
    if changes := _changes(year, before, False):
        year.save()
        _log(year.pk, year.organization_id, str(year.year), EventKind.IMPORTED if batch else EventKind.UPDATED, by,
             changes, batch)
    return year


@transaction.atomic
def approve_year(year: ObjectiveYear, *, approved_by_name: str, approved_on: date, evidence: str, by, batch=None):
    """Record top management's decision on the whole year's plan."""
    require_manager(by)
    year = _open_year(year)
    if year.status != YearStatus.PROPOSED:
        raise ContextServiceError(f'The {year.year} register is already approved.')
    if not approved_by_name.strip():
        raise ContextServiceError('Name who approved the register.')
    if not approved_on or approved_on > timezone.localdate():
        raise ContextServiceError('Give the date of approval; it cannot be in the future.')
    if not evidence.strip():
        raise ContextServiceError('Record the evidence of approval (signed register, minutes, email).')
    objectives = list(live(Objective, year.organization_id).filter(year=year))
    if not objectives:
        raise ContextServiceError('There are no objectives to approve.')
    blank = [str(o.number) for o in objectives if o.weight is None]
    if blank:
        raise ContextServiceError(f"Give a weight to objective {', '.join(blank)}.")
    total = sum(o.weight for o in objectives)
    if total != 100:
        raise ContextServiceError(f'The weights add up to {total.normalize():f}%; they must total 100%.')
    year.status, year.approved_by_name, year.approved_on = YearStatus.APPROVED, approved_by_name.strip(), approved_on
    year.approval_evidence, year.approval_recorded_by = evidence.strip(), by
    year.save()
    _log(year.pk, year.organization_id, str(year.year), EventKind.APPROVED, by, batch=batch,
         note=f'Approved by {year.approved_by_name} on {approved_on:%d %b %Y}. {year.approval_evidence}')
    return year


def closing_gaps(year: ObjectiveYear) -> list[str]:
    """What still stands in the way of closing the year."""
    gaps = []
    if year.status == YearStatus.PROPOSED:
        gaps.append('The register has not been approved.')
    if timezone.localdate() < date(year.year, 12, 1):
        gaps.append(f'The year can be closed from December {year.year}.')
    for o in live(Objective, year.organization_id).filter(year=year).order_by('number'):
        if o.assessment not in FINAL_ASSESSMENTS:
            gaps.append(f'Objective {o.number} needs a final assessment.')
        elif o.assessment != Assessment.ACHIEVED and not o.follow_up.strip():
            gaps.append(f'Objective {o.number} was not fully achieved: record what happens next.')
    return gaps


@transaction.atomic
def close_year(year: ObjectiveYear, *, note: str, by) -> ObjectiveYear:
    require_manager(by)
    year = _open_year(year)
    if gaps := closing_gaps(year):
        raise ContextServiceError(' '.join(gaps))
    year.status, year.closed_on, year.closed_by, year.closure_note = (
        YearStatus.CLOSED, timezone.localdate(), by, (note or '').strip())
    year.save()
    _log(year.pk, year.organization_id, str(year.year), EventKind.CLOSED, by, note=year.closure_note)
    return year


# ── Objectives, indicators and steps ─────────────────────────────────────────────

@transaction.atomic
def save_objective(*, year: ObjectiveYear, data: dict, by, objective: Objective | None = None, number: int | None = None,
                   reason='', batch=None, unlocked=False) -> Objective:
    require_manager(by)
    year, creating = _open_year(year), objective is None
    if creating:
        last = Objective.objects.filter(year=year).aggregate(m=Max('number'))['m'] or 0
        number = number or last + 1
        if Objective.objects.filter(year=year, number=number).exists():
            raise ContextServiceError(f'Number {number} has already been used in {year.year}; numbers are permanent.')
        objective = Objective(organization_id=year.organization_id, year=year, number=number, created_by=by,
                              ref=f'OBJ-{year.year}-{number:02d}')
    before = _set(objective, data, OBJECTIVE_FIELDS)
    if not objective.title:
        raise ContextServiceError('Describe the objective.')
    if objective.weight is not None and not 0 < objective.weight <= 100:
        raise ContextServiceError('The weight is a percentage above 0 and up to 100.')
    if s := objective.successor:
        if s.organization_id != year.organization_id or s.is_deleted or s.year.year <= year.year:
            raise ContextServiceError('Choose an objective of a later year as the one that continues this.')
    if objective.weight is not None:
        objective.weight = Decimal(str(objective.weight))
    changes = _changes(objective, before, creating)
    plan = 'the objectives' if creating else _names(f for f in changes if f in OBJECTIVE_PLAN)
    _check_lock(year, plan, reason, batch, unlocked)
    if creating or changes:
        objective.updated_by = by
        objective.save()
        _log_objective(objective, EventKind.IMPORTED if batch else EventKind.CREATED if creating else EventKind.UPDATED,
                       by, changes, batch, (reason or '').strip())
    return objective


@transaction.atomic
def delete_objective(objective: Objective, *, by, reason='') -> None:
    require_manager(by)
    year = _open_year(objective.year)
    _check_lock(year, 'the objectives', reason, None, False)
    objective.is_deleted, objective.deleted_at, objective.deleted_by = True, timezone.now(), by
    objective.save()
    _log_objective(objective, EventKind.DELETED, by, note=(reason or '').strip())


def _save_part(model, *, objective, data, by, part, fields, plan_fields, what, label, validate, reason, batch, unlocked):
    """Create or change an indicator or step; its history is kept on the objective."""
    require_manager(by)
    year, creating = _open_year(objective.year), part is None
    if creating:
        last = model.objects.filter(objective=objective).aggregate(m=Max('number'))['m'] or 0
        part = model(organization_id=objective.organization_id, objective=objective, number=last + 1)
    before = _set(part, data, fields)
    validate(part)
    changes = _changes(part, before, creating)
    plan = f'the {what}s' if creating else _names(f for f in changes if f in plan_fields)
    _check_lock(year, plan, reason, batch, unlocked)
    if creating or changes:
        part.save()
        shown = changes if not creating else {what: [None, getattr(part, label)]}
        _log_objective(objective, EventKind.IMPORTED if batch else EventKind.UPDATED, by,
                       {(f if creating else f'{what} {part.number}: {f}'): v for f, v in shown.items()}, batch,
                       (reason or '').strip())
    return part


@transaction.atomic
def save_indicator(*, objective, data, by, indicator=None, reason='', batch=None, unlocked=False) -> Indicator:
    def validate(i: Indicator):
        if not i.name:
            raise ContextServiceError('Name the indicator.')
        if i.override and not i.override_reason:
            raise ContextServiceError('Give the reason for overriding the calculated assessment.')
        if not i.override:
            i.override_reason = ''
        if i.source == Source.PI_ACCEPTED and i.unit != 'percent':
            raise ContextServiceError('The PI tracker figure is a percentage.')
    return _save_part(Indicator, objective=objective, data=data, by=by, part=indicator, fields=INDICATOR_FIELDS,
                      plan_fields=INDICATOR_PLAN, what='indicator', label='name', validate=validate, reason=reason,
                      batch=batch, unlocked=unlocked)


@transaction.atomic
def save_step(*, objective, data, by, step=None, reason='', batch=None, unlocked=False) -> ProgrammeStep:
    def validate(s: ProgrammeStep):
        if not s.action:
            raise ContextServiceError('Describe the action.')
        # The workbook's own "completed" claims import as written; in the app completion needs something to show.
        if batch is None and s.status in STEP_DONE and not (s.progress or s.evidence):
            raise ContextServiceError('Record the progress or evidence that shows the step is completed.')
    return _save_part(ProgrammeStep, objective=objective, data=data, by=by, part=step, fields=STEP_FIELDS,
                      plan_fields=STEP_PLAN, what='step', label='action', validate=validate, reason=reason,
                      batch=batch, unlocked=unlocked)


@transaction.atomic
def delete_part(part, *, by, reason='') -> None:
    require_manager(by)
    what = 'indicator' if isinstance(part, Indicator) else 'step'
    _check_lock(_open_year(part.objective.year), f'the {what}s', reason, None, False)
    part.is_deleted = True
    part.save(update_fields=['is_deleted', 'updated_at'])
    _log_objective(part.objective, EventKind.UPDATED, by,
                   {f'{what} {part.number} removed': [part.name if what == 'indicator' else part.action, None]},
                   note=(reason or '').strip())


# ── Actuals ──────────────────────────────────────────────────────────────────────

def month_last(year: int, month: int) -> date:
    return (date(year, month, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def period_range(year: int, period: str) -> tuple[date, date]:
    if period in QUARTERS:
        q = QUARTERS.index(period)
        return date(year, 3 * q + 1, 1), month_last(year, 3 * q + 3)
    if period in MONTHS:
        m = MONTHS.index(period) + 1
        return date(year, m, 1), month_last(year, m)
    return date(year, 1, 1), date(year, 12, 31)


def pi_figure(organization_id, year: int, period: str) -> dict | None:
    """Accepted PIs ÷ target over the period's months so far; None when nobody has a target."""
    from apps.observations.services import LeagueService
    start, end = period_range(year, period)
    today, credited, target, first = timezone.localdate(), 0, 0, start
    while first <= min(end, today):
        for row in LeagueService.rows(organization_id, first):
            if row.target:
                credited += min(row.accepted, row.target)
                target += row.target
        first = month_last(first.year, first.month) + timedelta(days=1)
    if not target:
        return None
    return {'value': round(Decimal(100 * credited) / target, 2), 'credited': credited, 'target': target,
            'to_date': end >= today}


def assess(indicator: Indicator, value) -> str:
    """The workbook's formula for one figure."""
    if indicator.target is None:
        return Result.NOT_SCORED
    if value is None:
        return Result.INSUFFICIENT
    met = {Rule.AT_LEAST: value >= indicator.target, Rule.AT_MOST: value <= indicator.target,
           Rule.BELOW: value < indicator.target}[indicator.rule]
    return Result.ACHIEVED if met else Result.NOT_ACHIEVED


def latest(indicator: Indicator) -> Measurement | None:
    """The indicator's actual: its most recent figure."""
    return max(indicator.measurements.all(), key=lambda m: (m.as_of, m.updated_at), default=None)


@transaction.atomic
def record_measurement(*, indicator: Indicator, period: str, value, by, evidence='', note='', as_of: date | None = None,
                       batch=None) -> Measurement:
    require_manager(by)
    objective = indicator.objective
    year, today = _open_year(objective.year), timezone.localdate()
    if period not in PERIODS:
        raise ContextServiceError('Choose the quarter, month or year to date the figure is for.')
    if value is None:
        raise ContextServiceError('Enter the actual figure. Leave it unrecorded when it is not known; do not enter 0.')
    value = Decimal(str(value)).quantize(Decimal('0.0001'))
    if value < 0 and indicator.unit != 'percent':
        raise ContextServiceError('The figure cannot be negative.')
    start, end = period_range(year.year, period)
    if start > today:
        raise ContextServiceError('That period has not started yet.')
    as_of = as_of or min(end, today)
    if as_of > today:
        raise ContextServiceError('The date the figure was taken is in the future.')
    if as_of < start:
        raise ContextServiceError('The date the figure was taken is before the period.')
    evidence, note = (evidence or '').strip(), (note or '').strip()
    if indicator.source == Source.PI_ACCEPTED and batch is None:
        tracker = pi_figure(year.organization_id, year.year, period)
        if tracker and tracker['value'] == value:
            evidence = evidence or f"PI tracker: {tracker['credited']} accepted of {tracker['target']} targeted"
        elif not note:
            raise ContextServiceError('This differs from the PI tracker. Explain why in the note.' if tracker else
                                      'The PI tracker has no figure for this period. Explain the source in the note.')
    if not evidence:
        raise ContextServiceError('Name the evidence for the figure.')
    current = Measurement.objects.filter(indicator=indicator, period=period).first()
    before = [_plain(current.value), current.evidence] if current else [None, None]
    if current and (current.value, current.evidence, current.note, current.as_of) == (value, evidence, note, as_of):
        return current
    measurement = current or Measurement(organization_id=year.organization_id, indicator=indicator, period=period)
    measurement.value, measurement.evidence, measurement.note = value, evidence, note
    measurement.as_of, measurement.recorded_by = as_of, by
    measurement.save()
    _log_objective(objective, EventKind.MEASURED, by,
                   {f'{indicator.name} ({period})': [before[0], _plain(value)], 'evidence': [before[1], evidence]}, batch, note)
    return measurement


# ── Quarterly effectiveness ──────────────────────────────────────────────────────

@transaction.atomic
def record_score(*, objective: Objective, quarter: int, score, evidence: str, by, batch=None) -> QuarterScore:
    require_manager(by)
    year = _open_year(objective.year)
    if not year.scored_quarterly:
        raise ContextServiceError(f'The {year.year} register has no quarterly scores.')
    if quarter not in (1, 2, 3, 4):
        raise ContextServiceError('Choose a quarter from Q1 to Q4.')
    if score not in SCORES:
        raise ContextServiceError('The score is 0, 1, 2 or 3 (see the Score Table).')
    if period_range(year.year, f'Q{quarter}')[0] > timezone.localdate():
        raise ContextServiceError(f'Q{quarter} {year.year} has not started yet.')
    if not (evidence or '').strip():
        raise ContextServiceError('Record the evidence behind the score.')
    row = QuarterScore.objects.filter(objective=objective, quarter=quarter).first()
    before = row.score if row else None
    if row and (row.score, row.evidence) == (score, evidence.strip()):
        return row
    row = row or QuarterScore(organization_id=year.organization_id, objective=objective, quarter=quarter)
    row.score, row.evidence, row.scored_by = score, evidence.strip(), by
    row.save()
    _log_objective(objective, EventKind.SCORED, by, {f'Q{quarter}': [before, score]}, batch,
                   f'{SCORES[score]}. {row.evidence}')
    return row


def weighted_score(objectives, quarter: int | None = None) -> dict:
    """
    Σ(weight × score ÷ 3) ÷ Σ(weight scored), as a percentage: for a quarter, or
    over every score so far. Unscored objectives are left out, never counted as 0.
    """
    earned = scored = Decimal(0)
    count = 0
    for o in objectives:
        for s in o.scores.all():
            if o.weight is not None and quarter in (None, s.quarter):
                earned += o.weight * s.score / MAX_SCORE
                scored += o.weight
                count += 1
    return {'percent': float(round(100 * earned / scored, 1)) if scored else None, 'scored': count,
            'weight_scored': float(scored) if quarter else None, 'objectives': len(objectives)}


# ── What is waiting ──────────────────────────────────────────────────────────────

def overdue(step: ProgrammeStep, today: date | None = None) -> bool:
    return bool(step.due_date and step.due_date < (today or timezone.localdate()) and step.status not in STEP_DONE)


def ended_quarters(year: int, today: date) -> list[int]:
    return [q for q in (1, 2, 3, 4) if period_range(year, f'Q{q}')[1] < today]


def attention(organization_id, today: date | None = None) -> list[dict]:
    """Per open year: approval pending, last quarter's scores and figures, overdue steps, year to close."""
    today = today or timezone.localdate()
    found = []
    years = ObjectiveYear.objects.filter(organization_id=organization_id).exclude(status=YearStatus.CLOSED)
    for year in years.order_by('year'):
        objectives = list(live(Objective, organization_id).filter(year=year).prefetch_related('scores'))
        approved = year.status == YearStatus.APPROVED
        ended = ended_quarters(year.year, today) if approved and year.scored_quarterly else []
        missing_figures = 0
        if ended:
            last = ended[-1]
            # A monthly or year-to-date figure taken in or after the quarter also covers it.
            covered = Measurement.objects.filter(organization_id=organization_id, indicator__objective__year=year,
                                                 as_of__gte=period_range(year.year, f'Q{last}')[0]
                                                 ).values_list('indicator_id', flat=True)
            missing_figures = live(Indicator, organization_id).filter(
                objective__in=objectives, target__isnull=False, reference_label='').exclude(pk__in=covered).count()
        steps = live(ProgrammeStep, organization_id).filter(objective__in=objectives, due_date__lt=today) if approved else []
        found.append({
            'year': year.year,
            'approval_pending': bool(objectives) and not approved,
            'scores_due': sum(1 for o in objectives for q in ended if q not in {s.quarter for s in o.scores.all()}),
            'figures_due': missing_figures,
            'figures_quarter': f'Q{ended[-1]}' if ended else None,
            'steps_overdue': sum(1 for s in steps if overdue(s, today)),
            'to_close': approved and today.year > year.year,
        })
    return found
