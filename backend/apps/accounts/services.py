from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .capabilities import (
    Capability,
    LEGACY_ROLE_ACCESS,
    PROFILE_CAPABILITIES,
    expand,
    legacy_role_for,
)
from .models import CapabilityGrant, JobRole, JobRoleAssignment, User, UserRole


class AccessServiceError(Exception):
    pass


class AccessService:
    """Access profiles, explicit capability grants and effective-dated job roles."""

    @staticmethod
    @transaction.atomic
    def set_access(*, user: User, profile: str, extra_capabilities, changed_by: User | None) -> User:
        """
        Replace a member's access: set the profile and make the set of active
        explicit grants equal ``extra_capabilities``. Grants already covered by
        the profile are not stored. Revoked grants are kept as history.
        """
        if not user.organization_id:
            raise AccessServiceError('Only organization members have access profiles.')
        extras = set(extra_capabilities) - set(expand(PROFILE_CAPABILITIES.get(profile, frozenset())))
        unknown = extras - set(Capability.values)
        if unknown:
            raise AccessServiceError(f"Unknown capabilities: {', '.join(sorted(unknown))}")

        active = {g.capability: g for g in user.capability_grants.filter(revoked_at__isnull=True)}
        now = timezone.now()
        for cap, grant in active.items():
            if cap not in extras:
                grant.revoked_at = now
                grant.revoked_by = changed_by
                grant.save(update_fields=['revoked_at', 'revoked_by'])
        for cap in extras - set(active):
            CapabilityGrant.objects.create(
                organization_id=user.organization_id, user=user, capability=cap, granted_by=changed_by,
            )

        user.access_profile = profile
        user.refresh_capabilities()
        user.role = legacy_role_for(profile, frozenset(extras), user.role)
        user.save(update_fields=['access_profile', 'role'])
        user.refresh_capabilities()
        return user

    @staticmethod
    def apply_legacy_role(user: User) -> None:
        """Give an account that only has a legacy ``role`` the equivalent access."""
        if user.access_profile:
            return
        profile, grants = LEGACY_ROLE_ACCESS.get(user.role, LEGACY_ROLE_ACCESS[UserRole.EMPLOYEE])
        User.objects.filter(pk=user.pk).update(access_profile=profile)
        user.access_profile = profile
        if user.organization_id:
            for cap in grants:
                CapabilityGrant.objects.get_or_create(
                    user=user, capability=cap, revoked_at=None,
                    defaults={'organization_id': user.organization_id, 'note': 'Mapped from legacy role'},
                )
        user.refresh_capabilities()

    @staticmethod
    def extra_capabilities(user: User) -> list[str]:
        return sorted(
            user.capability_grants.filter(revoked_at__isnull=True).values_list('capability', flat=True)
        )

    @staticmethod
    @transaction.atomic
    def assign_job_role(
        *, user: User, job_role: JobRole | None, effective_from: date | None, assigned_by: User | None,
    ) -> JobRoleAssignment | None:
        """
        End the member's open job-role assignment the day before ``effective_from``
        and open a new one. ``job_role=None`` just ends the current assignment.
        """
        if job_role is not None and job_role.organization_id != user.organization_id:
            raise AccessServiceError('Job role does not belong to the member’s organization.')
        effective_from = effective_from or timezone.localdate()
        current = (
            JobRoleAssignment.objects.select_for_update()
            .filter(user=user, effective_to__isnull=True).first()
        )
        if current:
            if job_role is not None and current.job_role_id == job_role.id:
                return current
            if effective_from <= current.effective_from:
                raise AccessServiceError(
                    'The new job role must start after the current one '
                    f'(current since {current.effective_from.isoformat()}).'
                )
            current.effective_to = effective_from - timedelta(days=1)
            current.save(update_fields=['effective_to'])
        if job_role is None:
            return None
        return JobRoleAssignment.objects.create(
            user=user, job_role=job_role, effective_from=effective_from, assigned_by=assigned_by,
        )

    @staticmethod
    def job_role_on(user: User, on: date) -> JobRole | None:
        """The job role a member held on a given date (used by effective-dated targets)."""
        assignment = (
            JobRoleAssignment.objects.filter(user=user, effective_from__lte=on)
            .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=on))
            .select_related('job_role').first()
        )
        return assignment.job_role if assignment else None

