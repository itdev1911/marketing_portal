"""Модель внутренних уведомлений пользователей."""
from django.conf import settings
from django.db import models


class Notification(models.Model):
    """Уведомление о ключевом событии (кампания, задача, отчёт и т.д.)."""

    class Type(models.TextChoices):
        CAMPAIGN = "campaign", "Кампания"
        TASK = "task", "Задача"
        REPORT = "report", "Отчёт"
        SYSTEM = "system", "Системное"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications",
        verbose_name="Получатель",
    )
    type = models.CharField("Тип", max_length=20, choices=Type.choices, default=Type.SYSTEM)
    message = models.CharField("Сообщение", max_length=500)
    is_read = models.BooleanField("Прочитано", default=False)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Уведомление"
        verbose_name_plural = "Уведомления"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.message[:40]}"
