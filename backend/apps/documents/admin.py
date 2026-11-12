from django.contrib import admin

from .models import Document, DocumentChangeRequest, DocumentRevision, Record, RecordClass


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ['doc_number', 'title', 'category', 'organization', 'is_withdrawn']
    list_filter = ['category', 'is_withdrawn']
    search_fields = ['doc_number', 'title', 'legacy_id']


@admin.register(DocumentRevision)
class DocumentRevisionAdmin(admin.ModelAdmin):
    """Read-only: revisions change only through the register workflow."""
    list_display = ['document', 'revision_number', 'status', 'effective_date', 'review_due']
    list_filter = ['status']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DocumentChangeRequest)
class DocumentChangeRequestAdmin(admin.ModelAdmin):
    list_display = ['reference_number', 'document', 'proposed_title', 'status', 'organization']
    list_filter = ['status']


@admin.register(RecordClass)
class RecordClassAdmin(admin.ModelAdmin):
    list_display = ['name', 'owner_role', 'retention_rule', 'organization', 'is_active']


@admin.register(Record)
class RecordAdmin(admin.ModelAdmin):
    list_display = ['reference_number', 'title', 'record_class', 'record_date', 'retain_until', 'disposed_at']
    readonly_fields = ['retain_until', 'disposed_at', 'disposed_by', 'disposal_authorized_by']
