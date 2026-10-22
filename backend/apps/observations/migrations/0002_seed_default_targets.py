"""
Seed GPS's default job roles and monthly PI targets for every existing
organization: Technician 2, Management 1, Administration 1 accepted reports
per month, effective from the first day of the month this migration runs (so
earlier months, before PIs existed, are not counted as missed).

Job roles are created only if the organization has none with that code.
Backward: deletes only the targets this migration created (tagged by note);
job roles are left in place because members may already be assigned to them.
Targets stay adjustable in the app (effective-dated).
"""
from datetime import date

from django.db import migrations

NOTE = 'Default GPS target (migration observations.0002)'
DEFAULTS = [('technician', 'Technician', 2), ('management', 'Management', 1), ('administration', 'Administration', 1)]


def forward(apps, schema_editor):
    Organization = apps.get_model('core', 'Organization')
    JobRole = apps.get_model('accounts', 'JobRole')
    PITarget = apps.get_model('observations', 'PITarget')
    start = date.today().replace(day=1)
    for org in Organization.objects.all():
        for code, name, target in DEFAULTS:
            role, _ = JobRole.objects.get_or_create(organization=org, code=code, defaults={'name': name})
            if not PITarget.objects.filter(organization=org, job_role=role).exists():
                PITarget.objects.create(
                    organization=org, job_role=role, monthly_target=target, effective_from=start, note=NOTE,
                )


def backward(apps, schema_editor):
    apps.get_model('observations', 'PITarget').objects.filter(note=NOTE).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('observations', '0001_initial'),
        ('accounts', '0004_map_legacy_roles'),
        ('core', '0002_organization_anonymous_reporting_enabled'),
    ]

    operations = [migrations.RunPython(forward, backward)]
