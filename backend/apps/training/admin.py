from django.contrib import admin

from .models import CompetenceRecord, CompetenceRequirement, Employee, TaskAuthorization, TrainingSession


@admin.register(CompetenceRequirement)
class CompetenceRequirementAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'category', 'critical', 'validity_months', 'in_programme', 'organization']
    list_filter = ['category', 'critical', 'in_programme']


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ['employee_id', 'name', 'job_role', 'roster_status', 'user', 'organization']
    list_filter = ['roster_status']


class ReadOnlyAdmin(admin.ModelAdmin):
    """Records change through the app so every change is in their history."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(CompetenceRecord)
class CompetenceRecordAdmin(ReadOnlyAdmin):
    list_display = ['employee', 'requirement', 'competence_state', 'completed_on', 'valid_until']


@admin.register(TaskAuthorization)
class TaskAuthorizationAdmin(ReadOnlyAdmin):
    list_display = ['employee', 'requirement', 'scope', 'decision', 'authorized_on', 'is_superseded']


@admin.register(TrainingSession)
class TrainingSessionAdmin(admin.ModelAdmin):
    list_display = ['reference_number', 'title', 'programme_year', 'planned_date', 'status', 'organization']
