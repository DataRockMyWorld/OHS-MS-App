"""
Training records move from logins to employees (GPS-HRF-720-004). Every login that has
training rows gets an employee (U001…, linked to the login), so no record is lost.
Authorization recorded on a competence record moves to the task authorization register.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    Employee = apps.get_model('training', 'Employee')
    Record = apps.get_model('training', 'CompetenceRecord')
    Applicability = apps.get_model('training', 'WorkerApplicability')
    Attendee = apps.get_model('training', 'SessionAttendee')
    Task = apps.get_model('training', 'AuthorizationTask')
    Authorization = apps.get_model('training', 'TaskAuthorization')
    Assignment = apps.get_model('accounts', 'JobRoleAssignment')
    User = apps.get_model('accounts', 'User')

    user_ids = set(Record.objects.values_list('user_id', flat=True))
    user_ids |= set(Applicability.objects.values_list('user_id', flat=True))
    user_ids |= set(Attendee.objects.values_list('user_id', flat=True))
    user_ids.discard(None)
    counters, employees = {}, {}
    for user in User.objects.filter(pk__in=user_ids).order_by('organization_id', 'first_name', 'last_name', 'email'):
        if user.organization_id is None:
            continue
        counters[user.organization_id] = counters.get(user.organization_id, 0) + 1
        open_role = Assignment.objects.filter(user=user, effective_to__isnull=True).order_by('-effective_from').first()
        employees[user.pk] = Employee.objects.create(
            organization_id=user.organization_id, employee_id=f'U{counters[user.organization_id]:03d}',
            name=(f'{user.first_name} {user.last_name}'.strip() or user.email), user=user, email=user.email,
            job_role_id=open_role.job_role_id if open_role else None,
        )
    for model in (Record, Applicability, Attendee):
        for row in model.objects.filter(user_id__in=employees):
            row.employee = employees[row.user_id]
            row.save(update_fields=['employee'])

    for record in Record.objects.exclude(authorized_on=None).select_related('requirement'):
        task, _ = Task.objects.get_or_create(
            organization_id=record.organization_id, code='M6',
            defaults={'task': 'Authorization recorded before GPS-HRF-720-009', 'is_active': False},
        )
        Authorization.objects.create(
            organization_id=record.organization_id, employee=record.employee, task=task,
            scope=(f'{record.requirement.name}: {record.authorization_scope}')[:255],
            decision='Authorized', approver=record.authorized_by_name, authorization_date=record.authorized_on,
            created_by_id=record.updated_by_id or record.requirement.created_by_id,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('training', '0002_employees_and_authorizations'),
        ('accounts', '0004_map_legacy_roles'),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
