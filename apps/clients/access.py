"""Правила видимости клиентской базы (персональные данные, 152-ФЗ)."""
from django.db.models import Q

from apps.accounts.models import User

from .models import Client


def clients_for(user):
    """Клиенты, доступные пользователю.

    - администратор: все;
    - менеджер: закреплённые за ним или пришедшие с его кампаний;
    - клиент: базу не видит.
    """
    if user.role == User.Role.ADMIN:
        return Client.objects.all()
    if user.role == User.Role.MANAGER:
        return Client.objects.filter(Q(manager=user) | Q(campaign__manager=user)).distinct()
    return Client.objects.none()
