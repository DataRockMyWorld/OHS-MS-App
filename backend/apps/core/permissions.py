"""
Shared capability-based DRF permissions.

Every module declares which capability reads, writes and deletes need:

    permission_classes = [requires(read=Capability.REGISTERS_VIEW, write=Capability.OHS_MANAGE)]

``delete`` defaults to ``write``. Object checks also confirm the object belongs
to the member's organization (querysets are scoped too; this is defence in depth).
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission


def _is_member(user) -> bool:
    return bool(user and user.is_authenticated and (user.organization_id or user.role == 'super_admin'))


class CapabilityPermission(BasePermission):
    read: str | None = None
    write: str | None = None
    delete: str | None = None

    def required(self, request) -> str | None:
        if request.method in SAFE_METHODS:
            return self.read
        if request.method == 'DELETE':
            return self.delete or self.write
        return self.write

    def has_permission(self, request, view):
        user = request.user
        if not _is_member(user):
            return False
        needed = self.required(request)
        return needed is None or user.has_capability(needed)

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == 'super_admin':
            return True
        org_id = getattr(obj, 'organization_id', None)
        return org_id is None or org_id == user.organization_id


def requires(read: str | None, write: str | None = None, delete: str | None = None):
    """Build a permission class. ``None`` means any organization member."""
    return type(
        'RequiresCapability',
        (CapabilityPermission,),
        {'read': read, 'write': write, 'delete': delete},
    )


class HasCapability(BasePermission):
    """Single capability for every method, e.g. HasCapability.of(Capability.OHS_MANAGE)."""
    capability: str = ''

    @classmethod
    def of(cls, capability: str):
        return type(f'Has_{capability}', (cls,), {'capability': capability})

    def has_permission(self, request, view):
        return _is_member(request.user) and request.user.has_capability(self.capability)

    def has_object_permission(self, request, view, obj):
        if request.user.role == 'super_admin':
            return True
        org_id = getattr(obj, 'organization_id', None)
        return org_id is None or org_id == request.user.organization_id
