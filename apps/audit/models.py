"""Журнал аудита действий пользователей."""
from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Запись о действии: вход, создание, изменение, удаление, скачивание, отчёт."""

    class Action(models.TextChoices):
        LOGIN = "login", "Вход"
        LOGIN_FAILED = "login_failed", "Неудачный вход"
        LOGOUT = "logout", "Выход"
        CREATE = "create", "Создание"
        UPDATE = "update", "Изменение"
        DELETE = "delete", "Удаление"
        DOWNLOAD = "download", "Скачивание файла"
        REPORT = "report", "Формирование отчёта"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="audit_logs", verbose_name="Пользователь",
    )
    action = models.CharField("Действие", max_length=20, choices=Action.choices)
    object_type = models.CharField("Тип объекта", max_length=100, blank=True)
    object_id = models.CharField("ID объекта", max_length=50, blank=True)
    object_repr = models.CharField("Описание объекта", max_length=255, blank=True)
    ip_address = models.GenericIPAddressField("IP-адрес", null=True, blank=True)
    created_at = models.DateTimeField("Время", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Запись аудита"
        verbose_name_plural = "Журнал аудита"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.created_at:%d.%m.%Y %H:%M} {self.user} {self.action}"
