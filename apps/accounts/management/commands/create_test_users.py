"""Создание трёх тестовых учётных записей для демонстрации и защиты ВКР.

Запуск: python manage.py create_test_users
Только для локальной разработки: в production пароли необходимо сменить или команду не запускать.
"""
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings

from apps.accounts.models import User

TEST_USERS = [
    ("admin@example.com", "admin123", User.Role.ADMIN, "Админ", "Админов"),
    ("manager@example.com", "manager123", User.Role.MANAGER, "Мария", "Менеджерова"),
    ("client@example.com", "client123", User.Role.CLIENT, "Клим", "Клиентов"),
]


class Command(BaseCommand):
    help = "Создаёт тестовые учётные записи (admin, manager, client)"

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Команда с известными паролями запрещена при DEBUG=False")
        for email, password, role, first, last in TEST_USERS:
            user, created = User.objects.get_or_create(
                email=email, defaults={"role": role, "first_name": first, "last_name": last}
            )
            user.role = role
            user.set_password(password)
            user.save()
            self.stdout.write(f"{'Создан' if created else 'Обновлён'}: {email} ({role})")
        # Профиль клиента в клиентской базе для тестового клиента
        from apps.clients.models import Client
        client_user = User.objects.get(email="client@example.com")
        Client.objects.get_or_create(
            user=client_user,
            defaults={"full_name": "Клиентов Клим", "email": client_user.email,
                      "source": Client.Source.SITE, "consent_given": True},
        )
