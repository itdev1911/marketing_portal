"""Демонстрационные данные для показа портала (кампании, задачи, клиенты, история, расписание).

Запуск: python manage.py seed_demo_data   (после create_test_users, только при DEBUG=True)

Те же данные при первом `migrate` создаёт миграция core.0002_demo_data; эта команда нужна, чтобы
дозагрузить их в уже существующую базу. Повторный запуск не создаёт дубликатов.
"""
from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.core.demo_data import load_demo_data


class Command(BaseCommand):
    help = "Создаёт демонстрационные кампании, задачи и клиентов"

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Демо-данные разрешено создавать только при DEBUG=True")
        if not User.objects.filter(email__in=["manager@example.com", "admin@example.com"]).count() == 2:
            raise CommandError("Сначала выполните: python manage.py create_test_users")
        load_demo_data(apps)
        self.stdout.write(self.style.SUCCESS("Демо-данные созданы (вторая учётная запись менеджера: "
                                             "manager2@example.com / manager2123)"))
