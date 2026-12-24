import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('training', '0003_users_to_employees'),
    ]

    operations = [
        migrations.RemoveConstraint(model_name='workerapplicability', name='uniq_worker_applicability'),
        migrations.RemoveConstraint(model_name='competencerecord', name='uniq_competence_record'),
        migrations.RemoveConstraint(model_name='sessionattendee', name='uniq_session_attendee'),
        migrations.RemoveField(model_name='workerapplicability', name='user'),
        migrations.RemoveField(model_name='competencerecord', name='user'),
        migrations.RemoveField(model_name='sessionattendee', name='user'),
        migrations.RemoveField(model_name='competencerecord', name='authorized_on'),
        migrations.RemoveField(model_name='competencerecord', name='authorized_by_name'),
        migrations.RemoveField(model_name='competencerecord', name='authorization_scope'),
        migrations.AlterField(
            model_name='workerapplicability', name='employee',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='applicability',
                                    to='training.employee'),
        ),
        migrations.AlterField(
            model_name='competencerecord', name='employee',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='records',
                                    to='training.employee'),
        ),
        migrations.AlterField(
            model_name='sessionattendee', name='employee',
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='attendance',
                                    to='training.employee'),
        ),
        migrations.AddConstraint(
            model_name='workerapplicability',
            constraint=models.UniqueConstraint(fields=('employee', 'requirement'), name='uniq_employee_applicability'),
        ),
        migrations.AddConstraint(
            model_name='competencerecord',
            constraint=models.UniqueConstraint(fields=('employee', 'requirement'), name='uniq_employee_competence_record'),
        ),
        migrations.AddConstraint(
            model_name='sessionattendee',
            constraint=models.UniqueConstraint(fields=('session', 'employee'), name='uniq_session_employee'),
        ),
        migrations.AlterModelOptions(
            name='trainingsession',
            options={'ordering': ['planned_date', 'created_at']},
        ),
    ]
