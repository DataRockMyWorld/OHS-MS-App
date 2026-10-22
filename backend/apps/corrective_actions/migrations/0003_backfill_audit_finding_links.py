"""
Link existing audit-raised actions to their finding through the new
source_audit_finding field. The original link (AuditFinding.corrective_action)
is left in place. Backward: clears only the new field.
"""
from django.db import migrations


def forward(apps, schema_editor):
    AuditFinding = apps.get_model('audits', 'AuditFinding')
    CorrectiveAction = apps.get_model('corrective_actions', 'CorrectiveAction')
    for finding in AuditFinding.objects.exclude(corrective_action__isnull=True).iterator():
        CorrectiveAction.objects.filter(
            pk=finding.corrective_action_id, source_audit_finding__isnull=True,
        ).update(source_audit_finding=finding)


def backward(apps, schema_editor):
    CorrectiveAction = apps.get_model('corrective_actions', 'CorrectiveAction')
    CorrectiveAction.objects.update(source_audit_finding=None)


class Migration(migrations.Migration):

    dependencies = [
        ('corrective_actions', '0002_action_tracker'),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
