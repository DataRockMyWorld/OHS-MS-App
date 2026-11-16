from django.contrib import admin

from .models import (
    ContextEvent, ContextIssue, ContextReview, ImportBatch, InterestedParty, ManagementSystemScope,
    RiskOrOpportunity,
)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Register changes go through the services so every change has a history entry."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ManagementSystemScope)
class ManagementSystemScopeAdmin(ReadOnlyAdmin):
    list_display = ['organization', 'approved_on', 'updated_by', 'updated_at']


@admin.register(ContextIssue)
class ContextIssueAdmin(ReadOnlyAdmin):
    list_display = ['ref', 'scope', 'swot', 'status', 'organization', 'is_deleted']
    list_filter = ['scope', 'swot', 'status']
    search_fields = ['ref', 'description']


@admin.register(InterestedParty)
class InterestedPartyAdmin(ReadOnlyAdmin):
    list_display = ['ref', 'name', 'scope', 'priority', 'organization', 'is_deleted']
    list_filter = ['scope', 'priority']
    search_fields = ['ref', 'name']


@admin.register(RiskOrOpportunity)
class RiskOrOpportunityAdmin(ReadOnlyAdmin):
    list_display = ['ref', 'status', 'organization', 'is_deleted']
    list_filter = ['status']
    search_fields = ['ref', 'risk', 'opportunity']


@admin.register(ContextReview)
class ContextReviewAdmin(ReadOnlyAdmin):
    list_display = ['held_on', 'climate_relevant', 'organization']


@admin.register(ImportBatch)
class ImportBatchAdmin(ReadOnlyAdmin):
    list_display = ['file_name', 'register', 'status', 'uploaded_by', 'created_at', 'organization']


@admin.register(ContextEvent)
class ContextEventAdmin(ReadOnlyAdmin):
    list_display = ['ref', 'register', 'kind', 'actor', 'created_at', 'organization']
