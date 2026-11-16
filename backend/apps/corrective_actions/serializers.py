from rest_framework import serializers
from apps.core.serializers import TenantScopedSerializerMixin
from django.contrib.auth import get_user_model

from .models import (
    CorrectiveAction, CorrectiveActionStatusHistory, EffectivenessReview, ExternalNotification, SiteVerification,
)
from .constants import CAStatus, VALID_STATUS_TRANSITIONS, EffectivenessRating, SOURCE_LINK_FIELDS
from .services import ActionShapeError, CorrectiveActionService

User = get_user_model()


class UserMinimalSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'full_name', 'email', 'job_title', 'role']
        read_only_fields = fields

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.email


class InvestigationStubSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    reference_number = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)


class IncidentStubSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    reference_number = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)


def source_link(obj: CorrectiveAction) -> dict | None:
    """The record this action comes from, as {type, id, label, path} for the UI."""
    field = SOURCE_LINK_FIELDS.get(obj.source_type)
    target = getattr(obj, field, None) if field else None
    if target is None:
        return None
    if field == 'source_investigation':
        return {'type': 'investigation', 'id': str(target.id), 'label': f'{target.reference_number} {target.title}', 'path': f'/investigations/{target.id}'}
    if field == 'source_incident':
        return {'type': 'incident', 'id': str(target.id), 'label': f'{target.reference_number} {target.title}', 'path': f'/incidents/{target.id}'}
    if field == 'source_audit_finding':
        return {'type': 'audit', 'id': str(target.id), 'label': f'{target.audit.reference_number} · {target.title}', 'path': f'/audits/{target.audit_id}'}
    if field == 'source_risk_assessment':
        return {'type': 'risk_assessment', 'id': str(target.id), 'label': f'{target.reference_number} {target.title}', 'path': f'/risk-assessments/{target.id}'}
    if field == 'source_legal_review':
        return {'type': 'legal_evaluation', 'id': str(target.id), 'label': f'{target.requirement.title} · reviewed {target.review_date}', 'path': f'/legal/{target.requirement_id}'}
    if field == 'source_issue':
        return {'type': 'issue', 'id': str(target.id), 'label': f'{target.reference_number} {target.title}', 'path': f'/issues/{target.id}'}
    if field == 'source_context_risk':
        return {'type': 'context_risk', 'id': str(target.id), 'label': target.title, 'path': f'/context/risks/{target.id}'}
    if field == 'source_objective':
        return {'type': 'objective', 'id': str(target.id), 'label': target.title, 'path': f'/objectives/{target.id}'}
    return None


def transitions_for(serializer, obj) -> list[str]:
    request = serializer.context.get('request')
    return CorrectiveActionService.allowed_transitions(obj, getattr(request, 'user', None))


class ExternalNotificationSerializer(serializers.ModelSerializer):
    recorded_by = UserMinimalSerializer(read_only=True)
    method_display = serializers.CharField(source='get_method_display', read_only=True)

    class Meta:
        model = ExternalNotification
        fields = ['id', 'notified_party', 'method', 'method_display', 'notified_on', 'notes', 'recorded_by', 'created_at']
        read_only_fields = ['id', 'recorded_by', 'created_at']


class SiteVerificationSerializer(serializers.ModelSerializer):
    verified_by = UserMinimalSerializer(read_only=True)
    outcome_display = serializers.CharField(source='get_outcome_display', read_only=True)

    class Meta:
        model = SiteVerification
        fields = ['id', 'visited_on', 'outcome', 'outcome_display', 'notes', 'verified_by', 'created_at']
        read_only_fields = ['id', 'verified_by', 'created_at']


class EffectivenessReviewSerializer(serializers.ModelSerializer):
    reviewer = UserMinimalSerializer(read_only=True)
    rating_display = serializers.CharField(source='get_rating_display', read_only=True)

    class Meta:
        model = EffectivenessReview
        fields = [
            'id', 'reviewer', 'review_date',
            'rating', 'rating_display',
            'evidence_description', 'notes',
            'next_review_date', 'created_at',
        ]
        read_only_fields = ['id', 'reviewer', 'created_at']


class EffectivenessReviewCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = EffectivenessReview
        fields = ['review_date', 'rating', 'evidence_description', 'notes', 'next_review_date']

    def validate(self, data):
        rating = data.get('rating')
        next_review_date = data.get('next_review_date')
        if rating in (EffectivenessRating.PARTIALLY_EFFECTIVE, EffectivenessRating.NOT_EFFECTIVE):
            if not next_review_date:
                raise serializers.ValidationError(
                    'next_review_date is required when rating is Partially Effective or Not Effective.'
                )
        return data


class CAStatusHistorySerializer(serializers.ModelSerializer):
    changed_by = UserMinimalSerializer(read_only=True)
    from_status_display = serializers.SerializerMethodField()
    to_status_display = serializers.SerializerMethodField()

    class Meta:
        model = CorrectiveActionStatusHistory
        fields = [
            'id', 'from_status', 'from_status_display',
            'to_status', 'to_status_display',
            'changed_by', 'comment', 'created_at',
        ]
        read_only_fields = fields

    def get_from_status_display(self, obj):
        return dict(CAStatus.choices).get(obj.from_status, obj.from_status)

    def get_to_status_display(self, obj):
        return dict(CAStatus.choices).get(obj.to_status, obj.to_status)


class CAListSerializer(serializers.ModelSerializer):
    assigned_to = UserMinimalSerializer(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    action_type_display = serializers.CharField(source='get_action_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    source_type_display = serializers.CharField(source='get_source_type_display', read_only=True)
    allowed_transitions = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    effectiveness_review_count = serializers.SerializerMethodField()
    source_investigation_reference = serializers.CharField(
        source='source_investigation.reference_number', read_only=True, default=None,
    )
    source_incident_reference = serializers.CharField(
        source='source_incident.reference_number', read_only=True, default=None,
    )

    class Meta:
        model = CorrectiveAction
        fields = [
            'id', 'reference_number', 'title',
            'action_type', 'action_type_display',
            'priority', 'priority_display',
            'status', 'status_display',
            'source_type', 'source_type_display',
            'source_investigation_reference', 'source_incident_reference',
            'assigned_to', 'responsibility', 'external_party',
            'target_date', 'implementation_date',
            'allowed_transitions', 'is_overdue', 'effectiveness_review_count',
            'created_at',
        ]
        read_only_fields = fields

    def get_allowed_transitions(self, obj):
        return transitions_for(self, obj)

    def get_is_overdue(self, obj):
        return obj.is_overdue

    def get_effectiveness_review_count(self, obj):
        if hasattr(obj, '_effectiveness_review_count'):
            return obj._effectiveness_review_count
        return obj.effectiveness_reviews.count()


class CADetailSerializer(serializers.ModelSerializer):
    assigned_to = UserMinimalSerializer(read_only=True)
    created_by = UserMinimalSerializer(read_only=True)
    closed_by = UserMinimalSerializer(read_only=True)
    follow_up_owner = UserMinimalSerializer(read_only=True)
    completed_by = UserMinimalSerializer(read_only=True)
    verified_by = UserMinimalSerializer(read_only=True)
    external_notifications = ExternalNotificationSerializer(many=True, read_only=True)
    site_verifications = SiteVerificationSerializer(many=True, read_only=True)
    source = serializers.SerializerMethodField()
    responsibility_display = serializers.CharField(source='get_responsibility_display', read_only=True)
    source_investigation = InvestigationStubSerializer(read_only=True)
    source_incident = IncidentStubSerializer(read_only=True)
    effectiveness_reviews = EffectivenessReviewSerializer(many=True, read_only=True)
    status_history = CAStatusHistorySerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    action_type_display = serializers.CharField(source='get_action_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    source_type_display = serializers.CharField(source='get_source_type_display', read_only=True)
    allowed_transitions = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = CorrectiveAction
        fields = [
            'id', 'reference_number', 'title', 'description',
            'action_type', 'action_type_display',
            'priority', 'priority_display',
            'status', 'status_display',
            'source_type', 'source_type_display',
            'source_investigation', 'source_incident', 'source',
            'assigned_to', 'created_by',
            'responsibility', 'responsibility_display', 'external_party', 'follow_up_owner',
            'planned_action', 'implementation_notes', 'implementation_evidence',
            'target_date', 'implementation_date',
            'completed_by', 'completed_at',
            'verified_by', 'verified_at', 'verification_notes',
            'effectiveness_requirement', 'effectiveness_na_reason',
            'closed_by', 'closed_at',
            'external_notifications', 'site_verifications',
            'effectiveness_reviews', 'status_history',
            'allowed_transitions', 'is_overdue',
            'created_at', 'updated_at',
        ]
        read_only_fields = fields

    def get_allowed_transitions(self, obj):
        return transitions_for(self, obj)

    def get_source(self, obj):
        return source_link(obj)

    def get_is_overdue(self, obj):
        return obj.is_overdue


class CACreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    """Related fields are tenant-scoped by the mixin; field combinations by the service."""

    class Meta:
        model = CorrectiveAction
        fields = [
            'title', 'description', 'action_type', 'priority',
            'source_type', *SOURCE_LINK_FIELDS.values(),
            'assigned_to', 'planned_action', 'target_date',
            'responsibility', 'external_party', 'follow_up_owner',
            'effectiveness_requirement', 'effectiveness_na_reason',
        ]

    def validate(self, data):
        try:
            CorrectiveActionService.validate_shape(data)
        except ActionShapeError as exc:
            raise serializers.ValidationError(exc.errors)
        return data


# Fields only the HSE Manager changes once an action exists.
HSE_ONLY_UPDATE_FIELDS = {'effectiveness_requirement', 'effectiveness_na_reason', 'responsibility'}


class CAUpdateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = CorrectiveAction
        fields = [
            'title', 'description', 'action_type', 'priority',
            'assigned_to', 'planned_action',
            'implementation_notes', 'implementation_evidence',
            'target_date', 'implementation_date',
            'responsibility', 'external_party', 'follow_up_owner',
            'effectiveness_requirement', 'effectiveness_na_reason',
        ]

    def validate(self, data):
        if self.instance and self.instance.status == CAStatus.CLOSED:
            raise serializers.ValidationError(
                'A closed corrective action cannot be edited. Reopen it first.'
            )
        request = self.context.get('request')
        restricted = HSE_ONLY_UPDATE_FIELDS & set(data)
        if restricted and request and not request.user.has_capability('ohs.manage'):
            raise serializers.ValidationError(
                {field: 'Only the HSE Manager can change this.' for field in sorted(restricted)}
            )
        if self.instance:
            merged = {
                field: getattr(self.instance, field)
                for field in ('responsibility', 'external_party', 'follow_up_owner',
                              'effectiveness_requirement', 'effectiveness_na_reason')
            }
            merged.update(data)
            try:
                CorrectiveActionService.validate_shape(merged)
            except ActionShapeError as exc:
                raise serializers.ValidationError(exc.errors)
        return data


class ExternalNotificationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExternalNotification
        fields = ['notified_party', 'method', 'notified_on', 'notes']


class SiteVerificationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteVerification
        fields = ['visited_on', 'outcome', 'notes']


class CATransitionSerializer(serializers.Serializer):
    new_status = serializers.ChoiceField(choices=CAStatus.choices)
    comment = serializers.CharField(required=False, allow_blank=True, default='')

    def validate_new_status(self, value):
        ca = self.context.get('ca')
        if ca:
            allowed = VALID_STATUS_TRANSITIONS.get(ca.status, [])
            if value not in allowed:
                raise serializers.ValidationError(
                    f"Cannot transition from '{ca.status}' to '{value}'. "
                    f"Allowed transitions: {allowed}"
                )
        return value


class CAStatsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    this_month = serializers.IntegerField()
    open_count = serializers.IntegerField()
    pending_review_count = serializers.IntegerField()
    closed_count = serializers.IntegerField()
    overdue_count = serializers.IntegerField()
