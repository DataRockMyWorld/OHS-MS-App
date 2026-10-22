from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import User


@receiver(post_save, sender=User)
def map_legacy_role_on_create(sender, instance, created, raw=False, **kwargs):
    """
    Accounts created with only a legacy ``role`` (createsuperuser, fixtures,
    older code paths) get the equivalent access profile and grants.
    """
    if created and not raw and not instance.access_profile:
        from .services import AccessService
        AccessService.apply_legacy_role(instance)
