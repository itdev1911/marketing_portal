"""Правила доступа к файлам хранилища."""
from django.db.models import Q

from apps.accounts.models import User

from .models import StoredFile


def files_for(user):
    """Файлы, доступные пользователю.

    - администратор: все;
    - менеджер: загруженные им и прикреплённые к его кампаниям;
    - клиент: хранилище недоступно.
    """
    if user.role == User.Role.ADMIN:
        return StoredFile.objects.all()
    if user.role == User.Role.MANAGER:
        return StoredFile.objects.filter(Q(uploaded_by=user) | Q(campaign__manager=user)).distinct()
    return StoredFile.objects.none()
