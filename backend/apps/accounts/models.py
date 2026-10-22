import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser

from .capabilities import ALL_CAPABILITIES, AccessProfile, PROFILE_CAPABILITIES, expand


class UserRole(models.TextChoices):
    SUPER_ADMIN = 'super_admin', 'Super Admin'
    ORG_ADMIN = 'org_admin', 'Organization Admin'
    HSE_MANAGER = 'hse_manager', 'HSE Manager'
    SUPERVISOR = 'supervisor', 'Supervisor'
    EMPLOYEE = 'employee', 'Employee'
    AUDITOR = 'auditor', 'Auditor'


class User(AbstractUser):
    """
    Custom user model. Email is the primary identifier for login.
    Organization FK is null only for Super Admins who span all tenants.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    organization = models.ForeignKey(
        'core.Organization',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='members',
    )
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.EMPLOYEE,
        db_index=True,
    )
    phone = models.CharField(max_length=20, blank=True)
    job_title = models.CharField(max_length=100, blank=True)
    department = models.ForeignKey(
        'core.Department',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='members',
    )
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)
    # Application permissions (see capabilities.py). Blank only until the
    # post-save signal maps a legacy ``role`` onto a profile and grants.
    access_profile = models.CharField(
        max_length=30,
        choices=AccessProfile.choices,
        blank=True,
        default='',
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'first_name', 'last_name']

    class Meta:
        db_table = 'accounts_user'
        ordering = ['first_name', 'last_name']

    def __str__(self):
        return self.get_full_name() or self.email

    @property
    def full_name(self):
        return self.get_full_name() or self.email

    # ── Capabilities ───────────────────────────────────────────────────────────

    @property
    def capabilities(self) -> frozenset[str]:
        """Profile defaults plus active explicit grants, with implications expanded."""
        cached = getattr(self, '_capability_cache', None)
        if cached is not None:
            return cached
        if not self.is_active:
            caps = frozenset()
        elif self.role == UserRole.SUPER_ADMIN:
            caps = ALL_CAPABILITIES
        else:
            granted = set()
            if self.pk:
                granted = set(
                    self.capability_grants.filter(revoked_at__isnull=True)
                    .values_list('capability', flat=True)
                )
            caps = expand(PROFILE_CAPABILITIES.get(self.access_profile, frozenset()) | granted)
        self._capability_cache = caps
        return caps

    def refresh_capabilities(self):
        self._capability_cache = None

    def has_capability(self, capability: str) -> bool:
        return capability in self.capabilities

    def is_org_admin_or_above(self):
        from .capabilities import Capability
        return self.has_capability(Capability.ORG_ADMINISTER)

    def is_hse_manager_or_above(self):
        from .capabilities import Capability
        return self.has_capability(Capability.OHS_MANAGE)

    @property
    def current_job_role_assignment(self):
        return (
            self.job_role_assignments.filter(effective_to__isnull=True)
            .select_related('job_role')
            .first()
        )


class CapabilityGrant(models.Model):
    """
    An explicit permission granted to one member on top of their access profile.
    Revoking keeps the row (revoked_at/by), so the grant history is preserved.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'core.Organization', on_delete=models.CASCADE, related_name='capability_grants',
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='capability_grants')
    capability = models.CharField(max_length=40)
    granted_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    granted_at = models.DateTimeField(auto_now_add=True)
    revoked_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'accounts_capability_grant'
        ordering = ['-granted_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'capability'],
                condition=models.Q(revoked_at__isnull=True),
                name='uniq_active_capability_grant',
            ),
        ]

    def __str__(self):
        return f"{self.capability} → {self.user_id}"


class JobRole(models.Model):
    """What a member does at the organization (e.g. Technician). Not a permission."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        'core.Organization', on_delete=models.CASCADE, related_name='job_roles',
    )
    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=50)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'accounts_job_role'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'code'], name='uniq_job_role_code_per_org'),
        ]

    def __str__(self):
        return self.name


class JobRoleAssignment(models.Model):
    """Effective-dated job role of a member. At most one open assignment per member."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='job_role_assignments')
    job_role = models.ForeignKey(JobRole, on_delete=models.PROTECT, related_name='assignments')
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'accounts_job_role_assignment'
        ordering = ['-effective_from']
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(effective_to__isnull=True),
                name='uniq_open_job_role_assignment',
            ),
            models.CheckConstraint(
                check=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F('effective_from')),
                name='job_role_assignment_dates_ordered',
            ),
        ]


# ── Notifications ──────────────────────────────────────────────────────────────

class NotificationType(models.TextChoices):
    INCIDENT_ASSIGNED = 'incident_assigned', 'Incident Assigned to You'
    CA_ASSIGNED = 'ca_assigned', 'Corrective Action Assigned to You'
    CA_OVERDUE = 'ca_overdue', 'Corrective Action Overdue'
    INVESTIGATION_ASSIGNED = 'investigation_assigned', 'Investigation Assigned to You'
    INVESTIGATION_OVERDUE = 'investigation_overdue', 'Investigation Overdue'
    GENERAL = 'general', 'General'


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='notifications'
    )
    organization = models.ForeignKey(
        'core.Organization',
        on_delete=models.CASCADE,
        null=True, blank=True,
        related_name='notifications',
    )
    notification_type = models.CharField(
        max_length=50,
        choices=NotificationType.choices,
        default=NotificationType.GENERAL,
    )
    title = models.CharField(max_length=255)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=500, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'accounts_notification'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.notification_type} → {self.user_id}"
