from rest_framework import serializers
from apps.core.serializers import TenantScopedSerializerMixin
from apps.core.models import Department
from .capabilities import AccessProfile, Capability
from .models import JobRole, User, UserRole, Notification
from .services import AccessService


class UserMinimalSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'full_name', 'email', 'role', 'job_title']
        read_only_fields = fields

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.email


class UserMeSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    organization_name = serializers.CharField(
        source='organization.name', read_only=True, default=None
    )
    organization_id = serializers.UUIDField(
        source='organization.id', read_only=True, default=None
    )
    capabilities = serializers.SerializerMethodField()
    job_role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name',
            'role', 'access_profile', 'capabilities', 'job_role', 'job_title', 'phone',
            'organization_id', 'organization_name',
        ]
        read_only_fields = fields

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.email

    def get_capabilities(self, obj):
        return sorted(obj.capabilities)

    def get_job_role(self, obj):
        return job_role_data(obj)


def job_role_data(user):
    assignment = user.current_job_role_assignment
    if not assignment:
        return None
    return {
        'id': str(assignment.job_role_id),
        'name': assignment.job_role.name,
        'code': assignment.job_role.code,
        'effective_from': assignment.effective_from.isoformat(),
    }


class JobRoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobRole
        fields = ['id', 'name', 'code', 'is_active']
        read_only_fields = ['id']


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ['id', 'name']


class UserDetailSerializer(TenantScopedSerializerMixin, serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(
        source='department.name', read_only=True, default=None
    )
    extra_capabilities = serializers.SerializerMethodField()
    job_role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name',
            'role', 'access_profile', 'extra_capabilities', 'job_role', 'job_title', 'phone',
            'department', 'department_name',
            'is_active', 'date_joined',
        ]
        read_only_fields = ['id', 'email', 'full_name', 'role', 'access_profile', 'date_joined']

    def get_extra_capabilities(self, obj):
        return AccessService.extra_capabilities(obj)

    def get_job_role(self, obj):
        return job_role_data(obj)

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.email


def validate_grantable_role(serializer, role):
    """
    super_admin spans every tenant, so only an existing super_admin may grant it.
    Organization admins can assign any role up to org_admin.
    """
    request = serializer.context.get('request')
    granted_by = getattr(request, 'user', None)
    if role == UserRole.SUPER_ADMIN and getattr(granted_by, 'role', None) != UserRole.SUPER_ADMIN:
        raise serializers.ValidationError('Only a super admin can grant the super admin role.')
    return role


class AccessFieldsMixin(serializers.Serializer):
    """
    Access is set either with ``access_profile`` (+ ``extra_capabilities``) or,
    for older clients, with a legacy ``role`` that is mapped to the equivalent
    profile and grants. Job roles are effective-dated.
    """
    access_profile = serializers.ChoiceField(choices=AccessProfile.choices, required=False)
    extra_capabilities = serializers.ListField(
        child=serializers.ChoiceField(choices=Capability.choices), required=False,
    )
    job_role = serializers.PrimaryKeyRelatedField(
        queryset=JobRole.objects.all(), required=False, allow_null=True,
    )
    job_role_effective_from = serializers.DateField(required=False)

    def validate_job_role(self, value):
        request = self.context.get('request')
        if value is not None and (not request or value.organization_id != request.user.organization_id):
            raise serializers.ValidationError('Job role does not belong to your organization.')
        return value


class UserInviteSerializer(AccessFieldsMixin, serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    role = serializers.ChoiceField(choices=UserRole.choices, default=UserRole.EMPLOYEE)
    job_title = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default='')
    department = serializers.UUIDField(required=False, allow_null=True, default=None)

    def validate_role(self, value):
        return validate_grantable_role(self, value)


class UserUpdateSerializer(AccessFieldsMixin, TenantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            'first_name', 'last_name', 'role', 'job_title', 'phone', 'department',
            'access_profile', 'extra_capabilities', 'job_role', 'job_role_effective_from',
        ]

    def validate_role(self, value):
        return validate_grantable_role(self, value)

    def validate_department(self, value):
        if value is None:
            return value
        request = self.context.get('request')
        if request and value.organization_id != request.user.organization_id:
            raise serializers.ValidationError('Department does not belong to your organization.')
        return value


# ── Notifications ─────────────────────────────────────────────────────────────

class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            'id', 'notification_type', 'title', 'body', 'link',
            'is_read', 'created_at',
        ]
        read_only_fields = fields
