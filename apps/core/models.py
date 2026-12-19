"""Системные настройки портала (раздел /admin/settings/)."""
from django.db import models


class SystemSetting(models.Model):
    """Параметр «ключ — значение», редактируемый администратором."""

    key = models.CharField("Ключ", max_length=100, unique=True)
    value = models.CharField("Значение", max_length=500, blank=True)
    description = models.CharField("Описание", max_length=255, blank=True)

    class Meta:
        verbose_name = "Системная настройка"
        verbose_name_plural = "Системные настройки"
        ordering = ["key"]

    def __str__(self):
        return self.key
