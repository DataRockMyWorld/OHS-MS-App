from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.accounts.capabilities import Capability
from apps.core.permissions import HasCapability


class CAPermission(BasePermission):
    """
    Capability-based permission for corrective action endpoints.

    Read: any member. Members without records.view_all see only actions
    assigned to them, raised by them or followed up by them (get_queryset).
    Create: actions.raise.
    Edit / progress: ohs.manage, or the assignee, creator or GPS follow-up owner
    (the service applies the finer transition rules).
    Delete: org.administer (enforced in CorrectiveActionViewSet.destroy).
    """

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if not (user.organization_id or user.role == 'super_admin'):
            return False
        if view.action == 'create':
            return user.has_capability(Capability.ACTIONS_RAISE)
        return True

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
        return obj.worked_by(user)


IsHSEManagerOrAbove = HasCapability.of(Capability.OHS_MANAGE)
IsOrgAdminOrAbove = HasCapability.of(Capability.ORG_ADMINISTER)
