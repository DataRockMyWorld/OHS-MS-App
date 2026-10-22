from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Investigation


@receiver(pre_save, sender=Investigation)
def remember_previous_lead(sender, instance, raw=False, **kwargs):
    """Snapshot the stored lead investigator so post_save can tell whether it changed."""
    if raw or instance._state.adding:
        instance._previous_lead_id = None
        return
    instance._previous_lead_id = (
        Investigation.objects.filter(pk=instance.pk).values_list('lead_investigator_id', flat=True).first()
    )


@receiver(post_save, sender=Investigation)
def notify_investigation_assigned(sender, instance, created, raw=False, **kwargs):
    """
    One notification when a lead investigator is assigned or changed. Saving
    other fields never re-notifies.
    """
    if raw or instance.lead_investigator_id is None:
        return
    if not created and getattr(instance, '_previous_lead_id', None) == instance.lead_investigator_id:
        return

    from apps.accounts.models import Notification, NotificationType

    Notification.objects.create(
        user_id=instance.lead_investigator_id,
        organization_id=instance.organization_id,
        notification_type=NotificationType.INVESTIGATION_ASSIGNED,
        title='Investigation assigned to you',
        body=f'You are the lead investigator for: {instance.title}',
        link=f'/investigations/{instance.id}',
    )
