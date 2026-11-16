"""
Write serializers validate shape and tenant ownership only; the rules live in
services.py. Read shapes are plain functions (the registers are read far more
than written, and the rating needs the organization's matrix).
"""
from rest_framework import serializers

from apps.core.serializers import TenantScopedSerializerMixin
from .constants import Effectiveness
from .models import (
    ContextEvent, ContextIssue, ContextReview, ImportBatch, InterestedParty, ManagementSystemScope, QuarterlyReview,
    RiskOrOpportunity,
)
from .services import ISSUE_FIELDS, PARTY_FIELDS, RISK_FIELDS, missing_detail, rating


class IssueWriteSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = ContextIssue
        fields = ISSUE_FIELDS
        extra_kwargs = {'ref': {'required': False, 'allow_blank': True}, 'description': {'required': False}}
        validators = []  # ref uniqueness among live rows is checked by the service


class PartyWriteSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = InterestedParty
        fields = PARTY_FIELDS
        extra_kwargs = {'ref': {'required': False, 'allow_blank': True}, 'name': {'required': False}}
        validators = []


class RiskWriteSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = RiskOrOpportunity
        fields = RISK_FIELDS
        extra_kwargs = {'ref': {'required': False, 'allow_blank': True}}
        validators = []


class QuarterSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    quarter = serializers.IntegerField(min_value=1, max_value=4)
    rating = serializers.ChoiceField(choices=Effectiveness.choices)
    evidence = serializers.CharField(allow_blank=True, required=False, default='')
    reviewed_on = serializers.DateField(required=False, allow_null=True, default=None)


class ResidualSerializer(serializers.Serializer):
    probability = serializers.IntegerField(min_value=1, max_value=5)
    effect = serializers.IntegerField(min_value=1, max_value=5)
    basis = serializers.CharField(allow_blank=True)
    assessed_on = serializers.DateField()


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContextReview
        fields = ['held_on', 'participants', 'worker_input', 'outcomes', 'climate_relevant', 'climate_reasons',
                  'climate_evidence', 'next_review_due']
        extra_kwargs = {f: {'required': False} for f in fields}


class ScopeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ManagementSystemScope
        fields = ['scope_statement', 'boundaries_and_applicability', 'activities_products_services', 'exclusions',
                  'approved_on', 'approved_by_name', 'approval_reference']
        extra_kwargs = {'scope_statement': {'required': False, 'allow_blank': True}}


class MatrixCellSerializer(serializers.Serializer):
    probability = serializers.IntegerField(min_value=1, max_value=5)
    effect = serializers.IntegerField(min_value=1, max_value=5)
    band = serializers.CharField()


# ── Read shapes ─────────────────────────────────────────────────────────────────

def _person(user):
    return {'id': str(user.id), 'full_name': user.full_name} if user else None


def _dept(dept):
    return {'id': str(dept.id), 'name': dept.name} if dept else None


def _common(entry) -> dict:
    return {
        'id': str(entry.id), 'ref': entry.ref, 'owner': _person(entry.owner),
        'monitoring_method': entry.monitoring_method, 'review_due': entry.review_due,
        'missing': missing_detail(entry), 'updated_at': entry.updated_at,
        'updated_by': entry.updated_by.full_name if entry.updated_by else None,
    }


def _responsibility(entry) -> dict:
    return {'lead_department': _dept(entry.lead_department),
            'supporting_departments': [_dept(d) for d in entry.supporting_departments.all()],
            'responsibility_note': entry.responsibility_note}


def issue_data(i: ContextIssue) -> dict:
    return {
        **_common(i), **_responsibility(i),
        'scope': i.scope, 'swot': i.swot, 'swot_display': i.get_swot_display() if i.swot else '',
        'recorded_on': i.recorded_on, 'description': i.description, 'effect_on_ohsms': i.effect_on_ohsms,
        'action': i.action, 'expected_result': i.expected_result, 'status': i.status,
        'status_display': i.get_status_display(), 'source_evidence': i.source_evidence,
        'affected_process': i.affected_process,
    }


def party_data(p: InterestedParty) -> dict:
    return {
        **_common(p),
        'scope': p.scope, 'name': p.name, 'needs_expectations': p.needs_expectations,
        'related_issues': p.related_issues, 'risk_or_opportunity': p.risk_or_opportunity,
        'legal_requirements': p.legal_requirements, 'legal_verified': p.legal_verified,
        'other_requirements': p.other_requirements, 'priority': p.priority,
        'priority_display': p.get_priority_display() if p.priority else '', 'source': p.source,
        'applicability': p.applicability, 'disposition': p.disposition,
    }


def quarter_data(q: QuarterlyReview) -> dict:
    return {'year': q.year, 'quarter': q.quarter, 'rating': q.rating, 'rating_display': q.get_rating_display(),
            'evidence': q.evidence, 'reviewed_on': q.reviewed_on, 'reviewed_by': q.reviewed_by.full_name}


def risk_data(r: RiskOrOpportunity, lookup: dict) -> dict:
    source = None
    if r.source_issue:
        source = {'kind': 'issue', 'id': str(r.source_issue.id), 'ref': r.source_issue.ref,
                  'label': r.source_issue.description, 'scope': r.source_issue.scope}
    elif r.source_party:
        source = {'kind': 'party', 'id': str(r.source_party.id), 'ref': r.source_party.ref,
                  'label': r.source_party.name, 'scope': r.source_party.scope}
    quarters = [quarter_data(q) for q in r.quarterly_reviews.all()]
    return {
        **_common(r), **_responsibility(r),
        # title/type keep the objectives link working
        'title': r.title, 'type': r.type, 'source': source,
        'risk': r.risk, 'rating': rating(lookup, r.probability, r.effect), 'risk_actions': r.risk_actions,
        'predicted': rating(lookup, r.predicted_probability, r.predicted_effect),
        'residual': rating(lookup, r.residual_probability, r.residual_effect),
        'residual_assessed_on': r.residual_assessed_on, 'residual_basis': r.residual_basis,
        'residual_assessed_by': r.residual_assessed_by.full_name if r.residual_assessed_by else None,
        'opportunity': r.opportunity, 'opportunity_actions': r.opportunity_actions,
        'opportunity_priority': r.opportunity_priority, 'opportunity_decision': r.opportunity_decision,
        'decision_reason': r.decision_reason, 'last_reviewed': r.last_reviewed, 'comments': r.comments,
        'performance_criteria': r.performance_criteria, 'expected_results': r.expected_results,
        'evidence_reference': r.evidence_reference, 'ineffectiveness_action': r.ineffectiveness_action,
        'status': r.status, 'status_display': r.get_status_display(),
        'quarters': quarters, 'latest_quarter': quarters[0] if quarters else None,
        'probability': r.probability, 'effect': r.effect,
        'predicted_probability': r.predicted_probability, 'predicted_effect': r.predicted_effect,
    }


def event_data(e: ContextEvent) -> dict:
    return {'id': str(e.id), 'kind': e.kind, 'kind_display': e.get_kind_display(), 'changes': e.changes,
            'note': e.note, 'actor': e.actor.full_name, 'created_at': e.created_at,
            'import_file': e.import_batch.file_name if e.import_batch else None}


def review_data(r: ContextReview) -> dict:
    return {'id': str(r.id), 'held_on': r.held_on, 'participants': r.participants, 'worker_input': r.worker_input,
            'outcomes': r.outcomes, 'climate_relevant': r.climate_relevant, 'climate_reasons': r.climate_reasons,
            'climate_evidence': r.climate_evidence, 'next_review_due': r.next_review_due,
            'recorded_by': r.recorded_by.full_name, 'created_at': r.created_at}


def batch_data(b: ImportBatch) -> dict:
    return {'id': str(b.id), 'register': b.register, 'register_display': b.get_register_display(),
            'file_name': b.file_name, 'document_number': b.document_number, 'revision': b.revision,
            'status': b.status, 'preview': b.preview, 'result': b.result, 'uploaded_by': b.uploaded_by.full_name,
            'created_at': b.created_at, 'applied_at': b.applied_at,
            'applied_by': b.applied_by.full_name if b.applied_by else None}
