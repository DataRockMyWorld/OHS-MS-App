"""Write serializers check shape and tenant ownership; rules live in services.py."""
from rest_framework import serializers

from apps.context.serializers import _person
from apps.core.serializers import TenantScopedSerializerMixin
from .constants import STATUS_FILL
from .models import Decision, Evaluation, LegalReview, LegalSource, Renewal, Requirement
from .services import (
    DECISION_FIELDS, EVALUATION_FIELDS, RENEWAL_FIELDS, REQUIREMENT_FIELDS, SOURCE_FIELDS, missing_detail,
    renewal_status,
)


def _writer(model_, fields_, **extra):
    class Writer(TenantScopedSerializerMixin, serializers.ModelSerializer):
        class Meta:
            model = model_
            fields = fields_
            extra_kwargs = {'ref': {'required': False, 'allow_blank': True},
                            'code': {'required': False, 'allow_blank': True},
                            'position': {'required': False}, **extra}
            validators = []
    Writer.__name__ = f'{model_.__name__}WriteSerializer'
    return Writer


RequirementWriteSerializer = _writer(Requirement, REQUIREMENT_FIELDS, requirement={'required': False},
                                     kind={'required': False})
SourceWriteSerializer = _writer(LegalSource, SOURCE_FIELDS, title={'required': False})
RenewalWriteSerializer = _writer(Renewal, RENEWAL_FIELDS, document_type={'required': False})
DecisionWriteSerializer = _writer(Decision, DECISION_FIELDS, question={'required': False})


class EvaluationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evaluation
        fields = EVALUATION_FIELDS
        extra_kwargs = {f: {'required': False} for f in fields}


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = LegalReview
        fields = ['kind', 'held_on', 'participants', 'changes_found', 'outcome', 'next_due']
        extra_kwargs = {f: {'required': False} for f in fields}


def source_brief(s: LegalSource | None) -> dict | None:
    return {'id': str(s.id), 'code': s.code, 'title': s.title, 'citation': s.citation} if s else None


def source_data(s: LegalSource, count: int | None = None) -> dict:
    return {**source_brief(s), 'topic': s.topic, 'status': s.status, 'note': s.note,
            'legacy_location': s.legacy_location, 'url': s.url, 'verification': s.verification,
            'checked_on': s.checked_on, 'position': s.position, 'superseded_by': source_brief(s.superseded_by),
            'superseded': bool(s.superseded_by_id) or 'SUPERSEDED' in s.verification.upper()
            or 'REPEALED' in s.status.upper(),
            'requirements': count, 'updated_at': s.updated_at}


def requirement_data(r: Requirement) -> dict:
    return {
        'id': str(r.id), 'ref': r.ref, 'kind': r.kind, 'position': r.position, 'source': source_brief(r.source),
        'party': r.party, 'source_type': r.source_type, 'theme': r.theme, 'clause': r.clause,
        'requirement': r.requirement, 'trigger': r.trigger, 'sites': r.sites, 'accountable': r.accountable,
        'supporting': r.supporting, 'proposed_applicability': r.proposed_applicability,
        'proposed_applicability_display': r.get_proposed_applicability_display() if r.proposed_applicability else '',
        'applicability': r.applicability, 'applicability_display': r.get_applicability_display(),
        'applicability_reason': r.applicability_reason, 'required_evidence': r.required_evidence,
        'cadence': r.cadence, 'regulator': r.regulator, 'document_version': r.document_version,
        'priority': r.priority, 'priority_display': r.get_priority_display(), 'caution': r.caution,
        'source_url': r.source_url, 'action_refs': r.action_refs, 'status': r.status,
        'status_display': r.get_status_display(), 'status_fill': STATUS_FILL.get(r.status),
        'last_assessed': r.last_assessed, 'evidence_reference': r.evidence_reference,
        'evidence_verified_by': r.evidence_verified_by, 'owner': _person(r.owner),
        'monitoring_method': r.monitoring_method, 'review_due': r.review_due, 'missing': missing_detail(r),
        'updated_at': r.updated_at, 'updated_by': r.updated_by.full_name if r.updated_by else None,
    }


def evaluation_data(e: Evaluation) -> dict:
    return {'id': str(e.id), 'number': e.number, 'status': e.status, 'status_display': e.get_status_display(),
            'evaluated_on': e.evaluated_on, 'evaluator': e.evaluator_name or e.evaluator.full_name,
            'recorded_by': e.evaluator.full_name, 'from_import': e.from_import,
            'evidence_examined': e.evidence_examined, 'coverage': e.coverage, 'finding': e.finding,
            'improvement': e.improvement, 'evidence_reference': e.evidence_reference, 'next_review': e.next_review,
            'created_at': e.created_at}


def renewal_data(r: Renewal) -> dict:
    code, label, days = renewal_status(r)
    return {'id': str(r.id), 'ref': r.ref, 'position': r.position,
            'requirement': {'id': str(r.requirement_id), 'ref': r.requirement.ref} if r.requirement_id else None,
            'document_type': r.document_type, 'holder': r.holder, 'asset': r.asset, 'required': r.required,
            'number': r.number, 'issue_date': r.issue_date, 'expiry_date': r.expiry_date,
            'internal_review_by': r.internal_review_by, 'accountable': r.accountable,
            'evidence_location': r.evidence_location, 'action_refs': r.action_refs, 'notes': r.notes,
            'alert': code, 'alert_display': label, 'days_to_expiry': days, 'updated_at': r.updated_at}


def decision_data(d: Decision) -> dict:
    return {'id': str(d.id), 'ref': d.ref, 'position': d.position, 'requirement_refs': d.requirement_refs,
            'requirements': [{'id': str(r.id), 'ref': r.ref} for r in d.requirements.all() if not r.is_deleted],
            'question': d.question, 'evidence_required': d.evidence_required, 'proposed': d.proposed,
            'outcome': d.outcome, 'reviewer': d.reviewer, 'decided_on': d.decided_on, 'reference': d.reference,
            'follow_up': d.follow_up, 'updated_at': d.updated_at}


def review_data(r: LegalReview) -> dict:
    return {'id': str(r.id), 'kind': r.kind, 'kind_display': r.get_kind_display(), 'held_on': r.held_on,
            'participants': r.participants, 'changes_found': r.changes_found, 'outcome': r.outcome,
            'next_due': r.next_due, 'recorded_by': r.recorded_by.full_name, 'created_at': r.created_at}
