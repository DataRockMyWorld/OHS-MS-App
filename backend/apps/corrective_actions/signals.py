from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import CorrectiveAction

# Who gets told, and what, when a person field on an action changes.
ASSIGNMENT_FIELDS = {
    'assigned_to_id': ('Corrective action assigned to you', 'You have been assigned: {title}'),
    'follow_up_owner_id': ('External action to follow up', 'You are the GPS follow-up owner for: {title}'),
}


@receiver(pre_save, sender=CorrectiveAction)
def remember_previous_assignees(sender, instance, raw=False, **kwargs):
    """Snapshot the stored assignees so post_save can tell whether they changed."""
    if raw or instance._state.adding:
        instance._previous_assignees = {}
        return
    instance._previous_assignees = (
        CorrectiveAction.objects.filter(pk=instance.pk).values(*ASSIGNMENT_FIELDS).first() or {}
    )


@receiver(post_save, sender=CorrectiveAction)
def notify_ca_assigned(sender, instance, created, raw=False, **kwargs):
    """
    One notification per new assignment: on create, or when the assignee (or
    follow-up owner) actually changes. Saving other fields never re-notifies.
    """
    if raw:
        return
    from apps.accounts.models import Notification, NotificationType

    previous = getattr(instance, '_previous_assignees', {})
    for field, (title, body) in ASSIGNMENT_FIELDS.items():
        user_id = getattr(instance, field)
        if user_id is None or (not created and previous.get(field) == user_id):
            continue
        Notification.objects.create(
            user_id=user_id,
            organization_id=instance.organization_id,
            notification_type=NotificationType.CA_ASSIGNED,
            title=title,
            body=body.format(title=instance.title),
            link=f'/corrective-actions/{instance.id}',
        )
