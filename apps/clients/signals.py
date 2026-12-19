"""Автоматическая запись истории статусов клиента."""
from django.db.models.signals import post_save, pre_save

from apps.audit.services import current_request

from .models import Client, ClientStatusChange


def remember_old_status(sender, instance, update_fields=None, raw=False, **kwargs):
    """Перед сохранением запоминает прежний статус (None — клиент новый)."""
    instance._old_status = None
    if raw or instance.pk is None:
        return
    if update_fields is not None and "status" not in update_fields:
        return  # статус не меняется — лишний запрос не нужен
    instance._old_status = Client.objects.filter(pk=instance.pk).values_list("status", flat=True).first()


def record_status_change(sender, instance, created, raw=False, **kwargs):
    """После сохранения пишет запись в историю, если статус новый или изменился."""
    if raw:
        return
    old = getattr(instance, "_old_status", None)
    if not created and (old is None or old == instance.status):
        return
    request = current_request()
    user = getattr(request, "user", None)
    ClientStatusChange.objects.create(
        client=instance, from_status="" if created else old, to_status=instance.status,
        changed_by=user if user is not None and user.is_authenticated else None,
    )


def connect():
    pre_save.connect(remember_old_status, sender=Client, dispatch_uid="client_old_status")
    post_save.connect(record_status_change, sender=Client, dispatch_uid="client_status_history")
