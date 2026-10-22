from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.accounts.capabilities import Capability
from apps.core.permissions import HasCapability


class InvestigationPermission(BasePermission):
    """
    Capability-based permission for investigation endpoints.

    Read: any member. Members without records.view_all see only investigations
    of incidents they reported (narrowed in get_queryset).
    Create: investigations.contribute.
    Edit: ohs.manage, or investigations.contribute for the lead investigator
    and team members.
    Delete: org.administer (enforced in InvestigationViewSet.destroy).
    """

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if not (user.organization_id or user.role == 'super_admin'):
            return False
        if request.method in SAFE_METHODS:
            return True
        return user.has_capability(Capability.INVESTIGATIONS_CONTRIBUTE)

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
        if not user.has_capability(Capability.INVESTIGATIONS_CONTRIBUTE):
            return False
        if obj.lead_investigator_id == user.id:
            return True
        return obj.team_members.filter(id=user.id).exists()


IsHSEManagerOrAbove = HasCapability.of(Capability.OHS_MANAGE)
IsOrgAdminOrAbove = HasCapability.of(Capability.ORG_ADMINISTER)
