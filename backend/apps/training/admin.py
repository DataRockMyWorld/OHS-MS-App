from django.contrib import admin

from .models import CompetenceRecord, CompetenceRequirement, TrainingSession


@admin.register(CompetenceRequirement)
class CompetenceRequirementAdmin(admin.ModelAdmin):
    list_display = ['name', 'kind', 'requires_assessment', 'requires_authorization', 'critical', 'organization']
    list_filter = ['kind', 'critical']


@admin.register(CompetenceRecord)
class CompetenceRecordAdmin(admin.ModelAdmin):
    """Read-only: records change through the app so every change is in their history."""
    list_display = ['user', 'requirement', 'competence_state', 'completed_on', 'valid_until', 'authorized_on']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(TrainingSession)
class TrainingSessionAdmin(admin.ModelAdmin):
    list_display = ['reference_number', 'title', 'planned_date', 'status', 'organization']
