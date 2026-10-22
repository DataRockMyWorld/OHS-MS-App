from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.accounts.capabilities import Capability
from apps.core.permissions import HasCapability


class IsOrganizationMember(BasePermission):
    """
    Base tenant check: user must belong to the same organization as the object.
    """

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user.is_authenticated:
            return False
        org_id = getattr(obj, 'organization_id', None)
        return org_id is not None and org_id == user.organization_id


class IncidentPermission(BasePermission):
    """
    Capability-based permission for incident endpoints.

    Read: any member. Members without records.view_all see only incidents they
    reported (narrowed in IncidentViewSet.get_queryset).
    Create: incidents.report.
    Edit / attachments: ohs.manage, or the reporter while the incident is a draft.
    Delete: org.administer (enforced in IncidentViewSet.destroy).
    """

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if not (user.organization_id or user.role == 'super_admin'):
            return False
        if request.method in SAFE_METHODS:
            return True
        if view.action == 'create':
            return user.has_capability(Capability.REPORT)
        return True  # object-level checks decide

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == 'super_admin':
            return True
        if obj.organization_id != user.organization_id:
            return False
        if request.method in SAFE_METHODS:
            return True
        if user.has_capability(Capability.OHS_MANAGE):
            return True
        return obj.reported_by_id == user.id and obj.status == 'draft'


# For transition, assign, review and stats endpoints.
IsHSEManagerOrAbove = HasCapability.of(Capability.OHS_MANAGE)
# For deletion.
IsOrgAdminOrAbove = HasCapability.of(Capability.ORG_ADMINISTER)
