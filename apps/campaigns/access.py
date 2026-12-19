"""Правила видимости кампаний и задач по ролям."""
from apps.accounts.models import User

from .models import Campaign, Task


def campaigns_for(user):
    """Кампании, доступные пользователю.

    - администратор: все;
    - менеджер: только свои (где он ответственный) — чужие не видит;
    - клиент: только опубликованные (без черновиков и отменённых), без финансовых данных.
    """
    if user.role == User.Role.ADMIN:
        return Campaign.objects.all()
    if user.role == User.Role.MANAGER:
        return Campaign.objects.filter(manager=user)
    return Campaign.objects.filter(
        status__in=[Campaign.Status.PLANNED, Campaign.Status.ACTIVE, Campaign.Status.COMPLETED]
    )


def tasks_for(user):
    """Задачи доступных пользователю кампаний (клиентам задачи не показываются)."""
    if user.role == User.Role.CLIENT:
        return Task.objects.none()
    return Task.objects.filter(campaign__in=campaigns_for(user)).select_related("campaign", "assignee")
