"""Вспомогательные функции для создания тестовых данных."""
from datetime import date

from apps.accounts.models import User
from apps.campaigns.models import Campaign
from apps.clients.models import Client

PASSWORD = "Test-pass-123"


def make_user(email, role=User.Role.MANAGER, **kw):
    return User.objects.create_user(email, PASSWORD, role=role, **kw)


def make_campaign(manager, **kw):
    data = dict(name="Кампания", channel="event", status="active", budget=1000, spent=100,
                leads_count=10, start_date=date(2026, 2, 1), end_date=date(2026, 3, 1), manager=manager)
    data.update(kw)
    return Campaign.objects.create(**data)


def make_client_record(**kw):
    data = dict(full_name="Иванов Иван", email="ivanov@example.com")
    data.update(kw)
    return Client.objects.create(**data)
