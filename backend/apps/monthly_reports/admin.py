from django.contrib import admin

from .models import InputDefinition, MonthlyReport, ReportSnapshot


@admin.register(InputDefinition)
class InputDefinitionAdmin(admin.ModelAdmin):
    list_display = ['label', 'code', 'unit', 'organization', 'is_active']


@admin.register(MonthlyReport)
class MonthlyReportAdmin(admin.ModelAdmin):
    list_display = ['month', 'organization', 'status', 'revision_number']
    readonly_fields = ['status', 'revision_number']


@admin.register(ReportSnapshot)
class ReportSnapshotAdmin(admin.ModelAdmin):
    """Read-only: approved snapshots never change."""
    list_display = ['report', 'revision_number', 'approved_by', 'approved_at', 'pdf_status']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
