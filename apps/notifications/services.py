"""Создание уведомлений о ключевых событиях."""
from .models import Notification


def notify(user, type_, message):
    """Создаёт уведомление пользователю (если получатель задан)."""
    if user is None:
        return None
    return Notification.objects.create(user=user, type=type_, message=message[:500])
