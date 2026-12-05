from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from catches.models import CatchDetail
from ships.models import Quota, Ship
from .services import (
    notify_catch_recorded,
    notify_quota_added,
    notify_quota_threshold,
    notify_ship_status,
)


@receiver(pre_save, sender=Ship)
def capture_previous_ship_captain(sender, instance, **kwargs):
    """Store previous captain_id before save so captain assignment changes trigger a notification."""
    if instance.pk:
        previous = Ship.objects.filter(pk=instance.pk).values("captain_id").first()
        instance._previous_captain_id = previous["captain_id"] if previous else None
    else:
        instance._previous_captain_id = None


@receiver(post_save, sender=Ship)
def handle_ship_saved(sender, instance, created, **kwargs):
    previous_captain_id = getattr(instance, "_previous_captain_id", None)
    transaction.on_commit(
        lambda: notify_ship_status(
            instance, created=created, previous_captain_id=previous_captain_id
        )
    )


@receiver(pre_save, sender=Quota)
def capture_previous_quota_amount(sender, instance, **kwargs):
    """Store previous quota amount so quota additions can trigger a notification."""
    if instance.pk:
        previous = Quota.objects.filter(pk=instance.pk).values("quota").first()
        instance._previous_quota_amount = float(previous["quota"]) if previous else None
    else:
        instance._previous_quota_amount = None


@receiver(post_save, sender=Quota)
def handle_quota_saved(sender, instance, created, **kwargs):
    previous_quota = getattr(instance, "_previous_quota_amount", None)
    current_quota = float(instance.quota or 0)
    added_amount = (
        current_quota - previous_quota
        if not created and previous_quota is not None and current_quota > previous_quota
        else 0.0
    )

    def _on_quota_commit():
        if created and current_quota > 0:
            notify_quota_added(instance, added_amount=current_quota, is_new=True)
        elif added_amount > 0:
            notify_quota_added(instance, added_amount=added_amount, is_new=False)
        notify_quota_threshold(instance)

    transaction.on_commit(_on_quota_commit)


@receiver(post_save, sender=CatchDetail)
def handle_catch_detail_created(sender, instance, created, **kwargs):
    if created:
        transaction.on_commit(lambda: notify_catch_recorded(instance))
