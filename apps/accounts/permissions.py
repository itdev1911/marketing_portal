"""Разграничение прав доступа по ролям (администратор / менеджер / клиент)."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied

from .models import User

ADMIN = User.Role.ADMIN
MANAGER = User.Role.MANAGER
CLIENT = User.Role.CLIENT
STAFF_ROLES = (ADMIN, MANAGER)  # сотрудники отдела маркетинга


def role_required(*roles):
    """Декоратор для функциональных представлений.

    Неавторизованного отправляет на вход, пользователю без нужной роли отвечает 403.
    """

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Mixin для классовых представлений: задайте allowed_roles = (...)."""

    allowed_roles = ()

    def test_func(self):
        return self.request.user.role in self.allowed_roles


def can_see_budget(user):
    """Бюджет кампаний видят только сотрудники; клиент — нет."""
    return user.is_authenticated and user.role in STAFF_ROLES
