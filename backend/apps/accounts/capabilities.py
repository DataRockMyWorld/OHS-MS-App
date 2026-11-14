"""
Application permissions, separate from job roles.

A member's effective capabilities are the defaults of their access profile plus
any capabilities explicitly granted to them (``CapabilityGrant`` rows that have
not been revoked). ``super_admin`` (legacy ``User.role``) spans every tenant and
holds every capability.

This module is the single backend source of the capability vocabulary. The
frontend mirror is ``frontend/src/lib/permissions.ts`` — keep them in sync.
"""
from django.db import models


class Capability(models.TextChoices):
    REPORT = 'incidents.report', 'Report incidents'
    RECORDS_VIEW_ALL = 'records.view_all', "View all incidents, investigations and actions"
    INVESTIGATIONS_CONTRIBUTE = 'investigations.contribute', 'Open and work on investigations'
    ACTIONS_RAISE = 'actions.raise', 'Raise corrective actions'
    REGISTERS_VIEW = 'registers.view', 'View planning registers, HIRA, legal and audits'
    DASHBOARD_VIEW = 'dashboard.view', 'View organization dashboards'
    REPORTS_VIEW = 'reports.view', 'View reports'
    TEAM_VIEW = 'team.view', 'View the team directory'
    DOCUMENTS_MAINTAIN = 'documents.maintain', 'Maintain the document register and distribution'
    TRAINING_MAINTAIN = 'training.maintain', 'Keep training, assessment and authorization records'
    OHS_MANAGE = 'ohs.manage', 'Manage OHS (HSE Manager)'
    ORG_ADMINISTER = 'org.administer', 'Administer members and access'


class AccessProfile(models.TextChoices):
    HSE_MANAGER = 'hse_manager', 'HSE Manager'
    STAFF = 'staff', 'Staff'
    MANAGEMENT_OBSERVER = 'management_observer', 'Management Observer'


# Managing OHS includes seeing and working on everything OHS. Administering
# members is deliberately not implied: it is granted on its own.
IMPLIED: dict[str, frozenset[str]] = {
    Capability.OHS_MANAGE: frozenset({
        Capability.REPORT,
        Capability.RECORDS_VIEW_ALL,
        Capability.INVESTIGATIONS_CONTRIBUTE,
        Capability.ACTIONS_RAISE,
        Capability.REGISTERS_VIEW,
        Capability.DASHBOARD_VIEW,
        Capability.REPORTS_VIEW,
        Capability.TEAM_VIEW,
        Capability.DOCUMENTS_MAINTAIN,
        Capability.TRAINING_MAINTAIN,
    }),
}

PROFILE_CAPABILITIES: dict[str, frozenset[str]] = {
    AccessProfile.HSE_MANAGER: frozenset({Capability.OHS_MANAGE}),
    # Staff see their own records and assigned actions (row-level, in querysets).
    AccessProfile.STAFF: frozenset({Capability.REPORT}),
    AccessProfile.MANAGEMENT_OBSERVER: frozenset({
        Capability.REPORT,
        Capability.DASHBOARD_VIEW,
        Capability.REPORTS_VIEW,
    }),
}

ALL_CAPABILITIES: frozenset[str] = frozenset(str(c) for c in Capability.values)


def expand(capabilities) -> frozenset[str]:
    """Add implied capabilities; values are returned as plain strings."""
    result = {str(c) for c in capabilities}
    for cap in list(result):
        result |= {str(c) for c in IMPLIED.get(cap, frozenset())}
    return frozenset(result)


# ── Legacy role mapping ────────────────────────────────────────────────────────
#
# Used once by migration accounts.0004 (and for accounts created through paths
# that only set ``role``, e.g. createsuperuser). Each legacy role keeps the
# access it had, expressed as a profile plus explicit grants, so nobody gains
# or loses access silently. The single deliberate change: auditors become
# management observers and can therefore submit reports (GPS rule).

LEGACY_ROLE_ACCESS: dict[str, tuple[str, frozenset[str]]] = {
    'super_admin': (AccessProfile.HSE_MANAGER, frozenset({Capability.ORG_ADMINISTER})),
    'org_admin': (AccessProfile.HSE_MANAGER, frozenset({Capability.ORG_ADMINISTER})),
    'hse_manager': (AccessProfile.HSE_MANAGER, frozenset()),
    'supervisor': (AccessProfile.STAFF, frozenset({
        Capability.RECORDS_VIEW_ALL,
        Capability.INVESTIGATIONS_CONTRIBUTE,
        Capability.ACTIONS_RAISE,
        Capability.REGISTERS_VIEW,
        Capability.DASHBOARD_VIEW,
        Capability.REPORTS_VIEW,
        Capability.TEAM_VIEW,
    })),
    'auditor': (AccessProfile.MANAGEMENT_OBSERVER, frozenset({
        Capability.RECORDS_VIEW_ALL,
        Capability.REGISTERS_VIEW,
    })),
    'employee': (AccessProfile.STAFF, frozenset()),
}


def legacy_role_for(profile: str, capabilities: frozenset[str], current_role: str) -> str:
    """
    The ``User.role`` value that best describes a profile + grants. ``role`` is
    kept in step so that rolling the code back leaves sensible legacy access.
    """
    if current_role == 'super_admin':
        return 'super_admin'
    if Capability.ORG_ADMINISTER in capabilities:
        return 'org_admin'
    if profile == AccessProfile.HSE_MANAGER or Capability.OHS_MANAGE in capabilities:
        return 'hse_manager'
    if capabilities & {Capability.INVESTIGATIONS_CONTRIBUTE, Capability.ACTIONS_RAISE}:
        return 'supervisor'
    if profile == AccessProfile.MANAGEMENT_OBSERVER:
        return 'auditor'
    return 'employee'
