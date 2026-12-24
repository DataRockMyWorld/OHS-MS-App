"""
Task authorization becomes a short record against a competency (HSP-720 §8): the
720-009 task catalogue and the 720-007 assessment / HSE verification columns go.

Rows carried over from M6 (task 'M6', scope "<competency>: <scope>") are linked to that
competency. Any other row cannot be mapped safely, so the migration stops and says so
rather than losing it.
"""
from django.db import migrations, models
import django.db.models.deletion


def link_requirements(apps, schema_editor):
    Authorization = apps.get_model('training', 'TaskAuthorization')
    Requirement = apps.get_model('training', 'CompetenceRequirement')
    unmapped = []
    for a in Authorization.objects.select_related('task'):
        requirement = None
        if a.task.code == 'M6' and ':' in a.scope:
            name, scope = a.scope.split(':', 1)
            requirement = Requirement.objects.filter(organization_id=a.organization_id, name=name.strip()).first()
            a.scope = scope.strip() or name.strip()
        if requirement is None or a.decision == 'Pending' or a.authorization_date is None:
            unmapped.append(f'{a.task.code} {a.scope}')
            continue
        a.requirement = requirement
        a.review_due = a.reassessment_due
        a.save(update_fields=['requirement', 'scope', 'review_due'])
    if unmapped:
        raise RuntimeError(
            'These task authorizations cannot be linked to a competency automatically; link or remove them '
            'before migrating: ' + ', '.join(unmapped))


class Migration(migrations.Migration):

    dependencies = [
        ('training', '0004_records_by_employee'),
    ]

    operations = [
        migrations.AddField(
            model_name='taskauthorization', name='requirement',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='authorizations', to='training.competencerequirement'),
        ),
        migrations.AddField(
            model_name='taskauthorization', name='review_due',
            field=models.DateField(blank=True, null=True, help_text='Reassessment or review due'),
        ),
        migrations.RunPython(link_requirements, migrations.RunPython.noop),
        migrations.AlterModelOptions(
            name='taskauthorization',
            options={'ordering': ['employee__employee_id', 'requirement__code', '-created_at']},
        ),
        migrations.RemoveField(model_name='taskauthorization', name='task'),
        migrations.DeleteModel(name='AuthorizationTask'),
        migrations.AlterField(
            model_name='taskauthorization', name='requirement',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='authorizations',
                                    to='training.competencerequirement'),
        ),
        migrations.RenameField(model_name='taskauthorization', old_name='authorization_date', new_name='authorized_on'),
        migrations.AlterField(model_name='taskauthorization', name='authorized_on', field=models.DateField()),
        migrations.AlterField(
            model_name='taskauthorization', name='approver',
            field=models.CharField(max_length=150, help_text='Operations approver'),
        ),
        migrations.AlterField(
            model_name='taskauthorization', name='decision',
            field=models.CharField(max_length=20, choices=[('Authorized', 'Authorized'), ('Supervised only', 'Supervised only'),
                                                           ('Restricted', 'Restricted')]),
        ),
        migrations.AlterField(
            model_name='taskauthorization', name='scope',
            field=models.CharField(max_length=255, help_text='Tasks, equipment or sites covered'),
        ),
        *[migrations.RemoveField(model_name='taskauthorization', name=f) for f in (
            'assessment_ref', 'assessment_date', 'assessor', 'rating', 'critical_result', 'hse_verification',
            'hse_reviewer', 'hse_date', 'authorization_ref', 'reassessment_due', 'annual_review_due',
            'credential_expiry', 'evidence_ref')],
    ]
