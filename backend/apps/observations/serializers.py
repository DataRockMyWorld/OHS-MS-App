from rest_framework import serializers

from apps.core.serializers import TenantScopedSerializerMixin
from .constants import Impact, PIStatus
from .models import Issue, PIPhoto, PIStatusHistory, PITarget, PotentialIncident


class PersonSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    full_name = serializers.CharField(read_only=True)


class PIPhotoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PIPhoto
        fields = ['id', 'client_upload_id', 'url', 'content_type', 'size', 'created_at']
        read_only_fields = fields

    def get_url(self, obj):
        # Relative for local storage (same origin as the app), signed URL on S3.
        return obj.file.url


class PIStatusHistorySerializer(serializers.ModelSerializer):
    changed_by = PersonSerializer(read_only=True)

    class Meta:
        model = PIStatusHistory
        fields = ['id', 'from_status', 'to_status', 'changed_by', 'comment', 'created_at']
        read_only_fields = fields


class IssueStubSerializer(serializers.ModelSerializer):
    class Meta:
        model = Issue
        fields = ['id', 'reference_number', 'title', 'status']
        read_only_fields = fields


class PIListSerializer(serializers.ModelSerializer):
    reported_by = PersonSerializer(read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    observation_type_display = serializers.CharField(source='get_observation_type_display', read_only=True)
    site_name = serializers.CharField(source='site.name', read_only=True, default=None)
    issue = IssueStubSerializer(read_only=True)
    photo_count = serializers.IntegerField(source='photos.count', read_only=True)

    class Meta:
        model = PotentialIncident
        fields = [
            'id', 'reference_number', 'client_submission_id', 'title',
            'observation_type', 'observation_type_display', 'impacts',
            'status', 'status_display', 'reported_by', 'site_name', 'location_detail',
            'occurred_at', 'submitted_at', 'credit_month', 'issue', 'is_duplicate', 'photo_count',
        ]
        read_only_fields = fields


class PIDetailSerializer(PIListSerializer):
    reviewed_by = PersonSerializer(read_only=True)
    photos = PIPhotoSerializer(many=True, read_only=True)
    status_history = PIStatusHistorySerializer(many=True, read_only=True)
    site = serializers.UUIDField(source='site_id', read_only=True)

    class Meta(PIListSerializer.Meta):
        fields = PIListSerializer.Meta.fields + [
            'description', 'immediate_action', 'site',
            'reviewed_by', 'reviewed_at', 'review_note', 'photos', 'status_history', 'updated_at',
        ]
        read_only_fields = fields


class PICreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    impacts = serializers.ListField(child=serializers.ChoiceField(choices=Impact.choices), required=False)

    class Meta:
        model = PotentialIncident
        fields = [
            'client_submission_id', 'observation_type', 'impacts', 'title', 'description',
            'immediate_action', 'site', 'location_detail', 'occurred_at',
        ]

    def validate_occurred_at(self, value):
        from django.utils import timezone
        if value > timezone.now() + timezone.timedelta(minutes=10):
            raise serializers.ValidationError('Occurred time cannot be in the future.')
        return value


class PhotoUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    client_upload_id = serializers.UUIDField()


class AcceptSerializer(TenantScopedSerializerMixin, serializers.Serializer):
    issue = serializers.PrimaryKeyRelatedField(queryset=Issue.objects.all(), required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default='')


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=True)


class RespondSerializer(serializers.Serializer):
    response = serializers.CharField(allow_blank=True)
    description = serializers.CharField(required=False)
    immediate_action = serializers.CharField(required=False, allow_blank=True)
    location_detail = serializers.CharField(required=False, allow_blank=True)


class IssueListSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    observation_type_display = serializers.CharField(source='get_observation_type_display', read_only=True)
    site_name = serializers.CharField(source='site.name', read_only=True, default=None)
    report_count = serializers.SerializerMethodField()
    open_action_count = serializers.SerializerMethodField()

    class Meta:
        model = Issue
        fields = [
            'id', 'reference_number', 'title', 'observation_type', 'observation_type_display',
            'site_name', 'location_detail', 'status', 'status_display',
            'report_count', 'open_action_count', 'created_at',
        ]
        read_only_fields = fields

    def get_report_count(self, obj):
        return obj.potential_incidents.filter(status=PIStatus.ACCEPTED).count()

    def get_open_action_count(self, obj):
        return obj.corrective_actions.filter(is_deleted=False).exclude(status='closed').count()


class IssueDetailSerializer(IssueListSerializer):
    reports = serializers.SerializerMethodField()
    actions = serializers.SerializerMethodField()
    created_by = PersonSerializer(read_only=True)
    closed_by = PersonSerializer(read_only=True)

    class Meta(IssueListSerializer.Meta):
        fields = IssueListSerializer.Meta.fields + [
            'description', 'created_by', 'closed_by', 'closed_at', 'closure_note', 'reports', 'actions',
        ]
        read_only_fields = fields

    def get_reports(self, obj):
        return [
            {'id': str(p.id), 'reference_number': p.reference_number, 'title': p.title,
             'reported_by': p.reported_by.full_name, 'submitted_at': p.submitted_at,
             'is_duplicate': p.is_duplicate}
            for p in obj.potential_incidents.filter(status=PIStatus.ACCEPTED).select_related('reported_by')
        ]

    def get_actions(self, obj):
        return [
            {'id': str(a.id), 'reference_number': a.reference_number, 'title': a.title,
             'status': a.status, 'status_display': a.get_status_display(),
             'responsibility': a.responsibility, 'external_party': a.external_party,
             'assigned_to': a.assigned_to.full_name if a.assigned_to else None,
             'follow_up_owner': a.follow_up_owner.full_name if a.follow_up_owner else None,
             'target_date': a.target_date, 'is_overdue': a.is_overdue}
            for a in obj.corrective_actions.filter(is_deleted=False).select_related('assigned_to', 'follow_up_owner')
        ]


class IssueCreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Issue
        fields = ['title', 'description', 'observation_type', 'site', 'location_detail']


class PITargetSerializer(serializers.ModelSerializer):
    job_role_name = serializers.CharField(source='job_role.name', read_only=True, default=None)

    class Meta:
        model = PITarget
        fields = ['id', 'job_role', 'job_role_name', 'monthly_target', 'effective_from', 'effective_to', 'note', 'created_at']
        read_only_fields = ['id', 'job_role_name', 'effective_to', 'created_at']


class PITargetCreateSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = PITarget
        fields = ['job_role', 'monthly_target', 'effective_from', 'note']
