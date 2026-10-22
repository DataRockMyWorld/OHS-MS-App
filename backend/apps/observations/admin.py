from django.contrib import admin

from .models import Issue, PITarget, PotentialIncident


@admin.register(PotentialIncident)
class PotentialIncidentAdmin(admin.ModelAdmin):
    list_display = ['reference_number', 'title', 'observation_type', 'status', 'reported_by', 'organization', 'submitted_at']
    list_filter = ['organization', 'status', 'observation_type']
    search_fields = ['reference_number', 'title']
    readonly_fields = [f.name for f in PotentialIncident._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ['reference_number', 'title', 'status', 'organization', 'created_at']
    list_filter = ['organization', 'status']
    search_fields = ['reference_number', 'title']


@admin.register(PITarget)
class PITargetAdmin(admin.ModelAdmin):
    """History is read-only here; schedule changes through the app."""
    list_display = ['organization', 'job_role', 'monthly_target', 'effective_from', 'effective_to']
    list_filter = ['organization']
    readonly_fields = [f.name for f in PITarget._meta.fields]

    def has_add_permission(self, request):
        return False
