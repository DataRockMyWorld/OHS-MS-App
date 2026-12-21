"""Write serializers check shape and tenant ownership; rules live in services.py."""
from rest_framework import serializers

from apps.context.serializers import _person
from apps.context.services import rating
from apps.core.serializers import TenantScopedSerializerMixin
from .models import Hazard, HazardAssessment, HiraReview, ValidationAction
from .services import HAZARD_FIELDS, VALIDATION_FIELDS, missing_detail


class HazardWriteSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Hazard
        fields = HAZARD_FIELDS
        extra_kwargs = {'ref': {'required': False, 'allow_blank': True}, 'hazard': {'required': False},
                        'position': {'required': False}}
        validators = []


class AssessmentWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = HazardAssessment
        fields = ['code', 'title', 'note']
        extra_kwargs = {'code': {'required': False, 'allow_blank': True}, 'title': {'required': False}}
        validators = []


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = HiraReview
        fields = ['held_on', 'reviewers', 'worker_input', 'outcome', 'next_review_due']
        extra_kwargs = {f: {'required': False} for f in fields}


class ValidationWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = ValidationAction
        fields = VALIDATION_FIELDS
        extra_kwargs = {f: {'required': False} for f in VALIDATION_FIELDS} | {'number': {'required': False, 'allow_blank': True}}
        validators = []


class VerifySerializer(serializers.Serializer):
    evidence = serializers.CharField(allow_blank=True)
    verified_on = serializers.DateField()


def assessment_data(a: HazardAssessment, count: int | None = None) -> dict:
    return {'id': str(a.id), 'code': a.code, 'title': a.title, 'note': a.note, 'position': a.position,
            'hazards': count}


def hazard_data(h: Hazard, lookup: dict) -> dict:
    return {
        'id': str(h.id), 'ref': h.ref, 'previous_ref': h.previous_ref, 'position': h.position,
        'category': h.category, 'source_area': h.source_area, 'original_source': h.original_source,
        'assessment': {'id': str(h.assessment_id), 'code': h.assessment.code, 'title': h.assessment.title},
        'source_ref': h.source_ref, 'activity': h.activity, 'hazard': h.hazard, 'hazardous_event': h.hazardous_event,
        'causes': h.causes, 'consequences': h.consequences, 'persons_exposed': h.persons_exposed,
        'initial_probability': h.initial_probability, 'initial_effect': h.initial_effect,
        'initial': rating(lookup, h.initial_probability, h.initial_effect),
        'preventive_controls': h.preventive_controls, 'protective_controls': h.protective_controls,
        'residual_probability': h.residual_probability, 'residual_effect': h.residual_effect,
        'residual': rating(lookup, h.residual_probability, h.residual_effect),
        'severity_basis': h.severity_basis, 'further_controls': h.further_controls,
        'responsible_function': h.responsible_function, 'review_status': h.review_status,
        'controls_verified_on': h.controls_verified_on,
        'controls_verified_by': h.controls_verified_by.full_name if h.controls_verified_by else None,
        'verification_evidence': h.verification_evidence,
        'acceptance': h.acceptance, 'acceptance_display': h.get_acceptance_display() if h.acceptance else '',
        'acceptance_note': h.acceptance_note, 'accepted_on': h.accepted_on,
        'accepted_by': h.accepted_by.full_name if h.accepted_by else None,
        'owner': _person(h.owner), 'review_due': h.review_due, 'missing': missing_detail(h),
        'updated_at': h.updated_at, 'updated_by': h.updated_by.full_name if h.updated_by else None,
    }


def review_data(r: HiraReview) -> dict:
    return {'id': str(r.id), 'held_on': r.held_on, 'reviewers': r.reviewers, 'worker_input': r.worker_input,
            'outcome': r.outcome, 'next_review_due': r.next_review_due, 'recorded_by': r.recorded_by.full_name}


def validation_data(v: ValidationAction) -> dict:
    return {'id': str(v.id), 'number': v.number, 'area': v.area, 'action': v.action, 'owner': v.owner,
            'status': v.status, 'status_display': v.get_status_display(), 'note': v.note, 'updated_at': v.updated_at,
            'updated_by': v.updated_by.full_name if v.updated_by else None}
