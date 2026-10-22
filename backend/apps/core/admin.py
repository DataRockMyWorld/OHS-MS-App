from django.contrib import admin
from .models import Organization, Site, Department


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'is_active', 'anonymous_reporting_enabled', 'created_at']
    list_filter = ['is_active', 'anonymous_reporting_enabled']
    search_fields = ['name', 'slug']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = ['name', 'organization', 'city', 'is_active']
    list_filter = ['organization', 'is_active']
    search_fields = ['name']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'organization', 'is_active']
    list_filter = ['organization', 'is_active']
    search_fields = ['name']
    readonly_fields = ['id', 'created_at', 'updated_at']
