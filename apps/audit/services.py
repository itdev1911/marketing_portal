"""Запись событий в журнал аудита и хранение «текущего запроса» (contextvars)."""
import ipaddress
import logging
from contextvars import ContextVar

from django.conf import settings

from .models import AuditLog

logger = logging.getLogger(__name__)

_current_request = ContextVar("audit_current_request", default=None)


def set_current_request(request):
    return _current_request.set(request)


def reset_current_request(token):
    _current_request.reset(token)


def current_request():
    return _current_request.get()


def get_client_ip(request):
    """IP клиента. X-Forwarded-For учитывается только при TRUST_X_FORWARDED_FOR=True (за Nginx)."""
    ip = None
    if request is not None:
        if getattr(settings, "TRUST_X_FORWARDED_FOR", False):
            forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
            ip = forwarded.split(",")[0].strip() if forwarded else None
        ip = ip or request.META.get("REMOTE_ADDR")
    try:
        return str(ipaddress.ip_address(ip)) if ip else None
    except ValueError:
        return None


def log(request, action, obj=None, *, user=None, object_type="", object_id="", object_repr=""):
    """Создаёт запись аудита. Ошибка журнала никогда не ломает основной запрос."""
    try:
        if user is None:
            u = getattr(request, "user", None)
            user = u if u is not None and u.is_authenticated else None
        if obj is not None:
            object_type = str(obj._meta.verbose_name)
            object_id = str(obj.pk)
            object_repr = str(obj)
        return AuditLog.objects.create(
            user=user, action=action, object_type=object_type[:100], object_id=str(object_id)[:50],
            object_repr=object_repr[:255], ip_address=get_client_ip(request),
        )
    except Exception:  # noqa: BLE001
        logger.exception("Не удалось записать событие аудита")
        return None
