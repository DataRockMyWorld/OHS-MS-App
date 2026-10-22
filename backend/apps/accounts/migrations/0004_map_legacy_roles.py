"""
Map each existing User.role onto an access profile plus explicit grants.

Forward: sets access_profile on every account that has none and creates the
grants listed below (tagged with NOTE). User.role is left untouched, so the
legacy column remains a complete record of who had what.

Backward: deletes only the grants this migration created (by NOTE) and clears
access_profile. Grants added later through the Team API are kept until
migration 0003 is reversed, which drops the table.

The mapping is frozen here on purpose; apps/accounts/capabilities.py
LEGACY_ROLE_ACCESS is the live copy used for newly created legacy accounts.
"""
from django.db import migrations

NOTE = 'Mapped from legacy role (migration accounts.0004)'

MAPPING = {
    'super_admin': ('hse_manager', ['org.administer']),
    'org_admin': ('hse_manager', ['org.administer']),
    'hse_manager': ('hse_manager', []),
    'supervisor': ('staff', [
        'records.view_all', 'investigations.contribute', 'actions.raise',
        'registers.view', 'dashboard.view', 'reports.view', 'team.view',
    ]),
    'auditor': ('management_observer', ['records.view_all', 'registers.view']),
    'employee': ('staff', []),
}


def forward(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    CapabilityGrant = apps.get_model('accounts', 'CapabilityGrant')
    for user in User.objects.filter(access_profile='').iterator():
        profile, grants = MAPPING.get(user.role, MAPPING['employee'])
        user.access_profile = profile
        user.save(update_fields=['access_profile'])
        if not user.organization_id:
            continue
        for cap in grants:
            if not CapabilityGrant.objects.filter(user=user, capability=cap, revoked_at__isnull=True).exists():
                CapabilityGrant.objects.create(
                    organization_id=user.organization_id, user=user, capability=cap, note=NOTE,
                )


def backward(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    CapabilityGrant = apps.get_model('accounts', 'CapabilityGrant')
    CapabilityGrant.objects.filter(note=NOTE).delete()
    User.objects.update(access_profile='')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_access_profiles_grants_job_roles'),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
