"""Write serializers check shape and tenant ownership; rules live in services.py."""
from rest_framework import serializers

from apps.context.serializers import _person
from apps.core.serializers import TenantScopedSerializerMixin
from .constants import PERIODS, QUARTERS, SCORES, Layout, Result, Source, YearStatus
from .models import Indicator, Measurement, Objective, ObjectiveYear, ProgrammeStep
from .services import (
    INDICATOR_FIELDS, OBJECTIVE_FIELDS, STEP_FIELDS, YEAR_FIELDS, assess, attention, closing_gaps, ended_quarters,
    latest, live, overdue, weighted_score,
)


def _writer(model_, fields_):
    class Writer(TenantScopedSerializerMixin, serializers.ModelSerializer):
        class Meta:
            model = model_
            fields = fields_
            extra_kwargs = {f: {'required': False} for f in fields_}
            validators = []
    Writer.__name__ = f'{model_.__name__}WriteSerializer'
    return Writer


# 'year' is needed on create and cannot change afterwards (checked in the view).
ObjectiveWriteSerializer = _writer(Objective, ['year', *OBJECTIVE_FIELDS])
IndicatorWriteSerializer = _writer(Indicator, INDICATOR_FIELDS)
StepWriteSerializer = _writer(ProgrammeStep, STEP_FIELDS)
YearWriteSerializer = _writer(ObjectiveYear, YEAR_FIELDS)


class YearCreateSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    layout = serializers.ChoiceField(choices=Layout.choices, default=Layout.REGISTER)
    document_number = serializers.CharField(max_length=40, required=False)


class ApproveSerializer(serializers.Serializer):
    approved_by_name = serializers.CharField(max_length=255)
    approved_on = serializers.DateField()
    evidence = serializers.CharField()


class MeasurementWriteSerializer(serializers.Serializer):
    period = serializers.ChoiceField(choices=PERIODS)
    value = serializers.DecimalField(max_digits=14, decimal_places=4)
    as_of = serializers.DateField(required=False, allow_null=True)
    evidence = serializers.CharField(required=False, allow_blank=True, default='')
    note = serializers.CharField(required=False, allow_blank=True, default='')


class ScoreSerializer(serializers.Serializer):
    quarter = serializers.IntegerField(min_value=1, max_value=4)
    score = serializers.IntegerField(min_value=0, max_value=3)
    evidence = serializers.CharField()


def _number(value):
    return None if value is None else float(value)


def measurement_data(m: Measurement, indicator: Indicator) -> dict:
    result = assess(indicator, m.value)
    return {'id': str(m.id), 'period': m.period, 'as_of': m.as_of, 'value': _number(m.value), 'evidence': m.evidence,
            'note': m.note, 'result': result, 'result_display': Result(result).label,
            'recorded_by': m.recorded_by.full_name, 'updated_at': m.updated_at}


def indicator_data(i: Indicator) -> dict:
    last = latest(i)
    calculated = assess(i, last.value if last else None)
    shown = i.override or calculated
    figures = sorted(i.measurements.all(), key=lambda m: (m.as_of, m.updated_at), reverse=True)
    return {
        'id': str(i.id), 'objective': str(i.objective_id), 'number': i.number, 'name': i.name,
        'target': _number(i.target), 'unit': i.unit, 'unit_display': i.get_unit_display(), 'rule': i.rule,
        'source': i.source, 'source_display': i.get_source_display(), 'period_note': i.period_note,
        'evidence_source': i.evidence_source, 'notes': i.notes, 'reference_label': i.reference_label,
        'actual': measurement_data(last, i) if last else None,
        'calculated': calculated, 'calculated_display': Result(calculated).label,
        'override': i.override, 'override_reason': i.override_reason,
        'result': 'reference' if i.reference_label else shown,
        'result_display': i.reference_label or Result(shown).label,
        'measurements': [measurement_data(m, i) for m in figures],
    }


def step_data(s: ProgrammeStep) -> dict:
    return {'id': str(s.id), 'objective': str(s.objective_id), 'number': s.number, 'action': s.action,
            'timing': s.timing, 'due_date': s.due_date, 'responsible': s.responsible, 'status': s.status,
            'status_display': s.get_status_display(), 'progress': s.progress, 'evidence': s.evidence,
            'overdue': overdue(s)}


def _brief(o: Objective | None):
    return {'id': str(o.id), 'ref': o.ref, 'year': o.year.year, 'title': o.short_title or o.title} if o else None


def objective_data(o: Objective) -> dict:
    text = ('title', 'short_title', 'present_status', 'target', 'time_frame', 'derived_from', 'legal_refs', 'programme',
            'responsibility', 'budget', 'remark', 'criteria', 'expected_results', 'overall_target',
            'evidence_reference', 'monitoring_frequency', 'smart_assessment', 'assessment', 'evaluation',
            'evidence_to_retrieve', 'review_owner', 'result', 'follow_up')
    risk = o.risk_or_opportunity
    return {
        'id': str(o.id), 'ref': o.ref, 'number': o.number, 'year': o.year.year, 'year_id': str(o.year_id),
        'year_status': o.year.status, 'scored_quarterly': o.year.scored_quarterly,
        **{f: getattr(o, f) for f in text},
        'assessment_display': o.get_assessment_display() if o.assessment else '', 'weight': _number(o.weight),
        'owner': _person(o.owner), 'successor': _brief(o.successor),
        'risk_or_opportunity': {'id': str(risk.id), 'title': risk.title} if risk else None,
        'scores': {str(s.quarter): {'score': s.score, 'meaning': SCORES[s.score], 'evidence': s.evidence,
                                    'scored_by': s.scored_by.full_name, 'updated_at': s.updated_at}
                   for s in o.scores.all()},
        'indicators': [indicator_data(i) for i in o.live_indicators],
        'steps': [step_data(s) for s in o.live_steps],
        'updated_at': o.updated_at, 'updated_by': o.updated_by.full_name if o.updated_by else None,
    }


def year_data(y: ObjectiveYear, today) -> dict:
    objectives = list(live(Objective, y.organization_id).filter(year=y).prefetch_related('scores'))
    waiting = next((a for a in attention(y.organization_id, today) if a['year'] == y.year), None)
    return {
        'id': str(y.id), 'year': y.year, 'layout': y.layout, 'scored_quarterly': y.scored_quarterly,
        **{f: getattr(y, f) for f in YEAR_FIELDS},
        'status': y.status, 'status_display': y.get_status_display(),
        'approved_by_name': y.approved_by_name, 'approved_on': y.approved_on, 'approval_evidence': y.approval_evidence,
        'approval_recorded_by': y.approval_recorded_by.full_name if y.approval_recorded_by else None,
        'closed_on': y.closed_on, 'closed_by': y.closed_by.full_name if y.closed_by else None,
        'closure_note': y.closure_note, 'objectives': len(objectives),
        'weight_total': float(sum(o.weight or 0 for o in objectives)),
        'quarters': {q: weighted_score(objectives, n) for n, q in enumerate(QUARTERS, start=1)} if y.scored_quarterly else None,
        'to_date': weighted_score(objectives) if y.scored_quarterly else None,
        'ended_quarters': ended_quarters(y.year, today),
        'attention': waiting,
        'closing_gaps': closing_gaps(y) if y.status != YearStatus.CLOSED else [],
    }


def uses_tracker(i: Indicator) -> bool:
    return i.source == Source.PI_ACCEPTED
