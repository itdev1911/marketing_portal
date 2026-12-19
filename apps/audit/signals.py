"""Сигналы аудита: вход/выход и создание/изменение/удаление ключевых объектов.

Записываются только события внутри HTTP-запроса (команды управления, миграции и
тестовые фикстуры в журнал не попадают).
"""
from django.apps import apps
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_delete, post_save

from .models import AuditLog
from .services import current_request, log

# Модели, изменения которых фиксируются в журнале
TRACKED_MODELS = [
    "accounts.User", "campaigns.Campaign", "campaigns.Task", "clients.Client",
    "storage.StoredFile", "reports.Report", "reports.ReportSchedule", "feedback.Feedback", "core.SystemSetting",
]


def on_save(sender, instance, created, raw=False, update_fields=None, **kwargs):
    request = current_request()
    if raw or request is None:
        return
    if update_fields and set(update_fields) == {"last_login"}:
        return  # служебное обновление при входе — не считаем изменением
    if created and sender._meta.label == "reports.Report":
        action = AuditLog.Action.REPORT  # создание файла отчёта = формирование отчёта
    else:
        action = AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE
    log(request, action, instance)


def on_delete(sender, instance, **kwargs):
    request = current_request()
    if request is not None:
        log(request, AuditLog.Action.DELETE, instance)


def on_login(sender, request, user, **kwargs):
    log(request, AuditLog.Action.LOGIN, user=user, object_type="Пользователь",
        object_id=str(user.pk), object_repr=str(user))


def on_logout(sender, request, user, **kwargs):
    if user is not None:
        log(request, AuditLog.Action.LOGOUT, user=user, object_type="Пользователь",
            object_id=str(user.pk), object_repr=str(user))


def on_login_failed(sender, credentials, request=None, **kwargs):
    # В журнал попадает только введённый email (пароль никогда не сохраняется)
    log(request, AuditLog.Action.LOGIN_FAILED, object_type="Пользователь",
        object_repr=str(credentials.get("username", ""))[:255])


def connect():
    for label in TRACKED_MODELS:
        model = apps.get_model(label)
        post_save.connect(on_save, sender=model, dispatch_uid=f"audit_save_{label}")
        post_delete.connect(on_delete, sender=model, dispatch_uid=f"audit_delete_{label}")
    user_logged_in.connect(on_login, dispatch_uid="audit_login")
    user_logged_out.connect(on_logout, dispatch_uid="audit_logout")
    user_login_failed.connect(on_login_failed, dispatch_uid="audit_login_failed")
