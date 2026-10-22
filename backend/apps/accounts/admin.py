from django.contrib import admin
from .models import CapabilityGrant, JobRole, JobRoleAssignment


@admin.register(JobRole)
class JobRoleAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'organization', 'is_active']
    list_filter = ['organization', 'is_active']
    search_fields = ['name', 'code']
    readonly_fields = ['id', 'created_at']


@admin.register(JobRoleAssignment)
class JobRoleAssignmentAdmin(admin.ModelAdmin):
    """History is read-only here; assignments change through the Team API."""
    list_display = ['user', 'job_role', 'effective_from', 'effective_to']
    list_filter = ['job_role__organization', 'job_role']
    readonly_fields = [f.name for f in JobRoleAssignment._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(CapabilityGrant)
class CapabilityGrantAdmin(admin.ModelAdmin):
    """Grant history is read-only here; access changes through the Team API."""
    list_display = ['user', 'capability', 'organization', 'granted_at', 'revoked_at']
    list_filter = ['organization', 'capability']
    readonly_fields = [f.name for f in CapabilityGrant._meta.fields]

    def has_add_permission(self, request):
        return False
