"""Юнит-тесты моделей."""
from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.campaigns.models import Campaign, Task
from apps.clients.models import Client

from .factories import make_campaign, make_user

pytestmark = pytest.mark.django_db


def test_campaign_end_before_start_is_invalid(manager):
    c = Campaign(name="x", manager=manager, start_date=date(2026, 5, 1), end_date=date(2026, 1, 1))
    with pytest.raises(ValidationError) as e:
        c.clean()
    assert "end_date" in e.value.message_dict


def test_campaign_spent_over_budget_is_invalid(manager):
    c = Campaign(name="x", manager=manager, budget=100, spent=200,
                 start_date=date(2026, 1, 1), end_date=date(2026, 2, 1))
    with pytest.raises(ValidationError) as e:
        c.clean()
    assert "spent" in e.value.message_dict


def test_campaign_reports_all_errors_at_once(manager):
    c = Campaign(name="x", manager=manager, budget=100, spent=200,
                 start_date=date(2026, 5, 1), end_date=date(2026, 1, 1))
    with pytest.raises(ValidationError) as e:
        c.clean()
    assert set(e.value.message_dict) == {"end_date", "spent"}


def test_campaign_cost_per_lead(manager):
    assert make_campaign(manager, spent=500, leads_count=10).cost_per_lead == 50
    assert make_campaign(manager, leads_count=0).cost_per_lead is None


def test_campaign_str_and_url(manager):
    c = make_campaign(manager, name="ДОД")
    assert str(c) == "ДОД"
    assert c.get_absolute_url() == f"/campaigns/{c.pk}/"


def test_task_str(manager):
    t = Task.objects.create(campaign=make_campaign(manager), title="Баннер")
    assert str(t) == "Баннер"


def test_client_str_and_url():
    c = Client.objects.create(full_name="Петров")
    assert str(c) == "Петров" and c.get_absolute_url() == f"/clients/{c.pk}/"


def test_create_user_requires_email():
    with pytest.raises(ValueError):
        User.objects.create_user("", "pass")


def test_default_role_is_client():
    assert User.objects.create_user("a@a.ru", "p").role == User.Role.CLIENT


def test_create_superuser_is_admin():
    u = User.objects.create_superuser("root@a.ru", "p")
    assert u.role == User.Role.ADMIN and u.is_staff and u.is_superuser


def test_admin_privileges_follow_role():
    u = make_user("m@a.ru", User.Role.MANAGER)
    assert not u.is_staff and not u.is_superuser
    u.role = User.Role.ADMIN
    u.save(update_fields=["role"])
    u.refresh_from_db()
    assert u.is_staff and u.is_superuser
    u.role = User.Role.CLIENT
    u.save(update_fields=["role"])
    u.refresh_from_db()
    assert not u.is_staff and not u.is_superuser


def test_role_properties(admin, manager, client_user):
    assert admin.is_admin_role and manager.is_manager_role and client_user.is_client_role
    assert str(admin) == "admin@example.com"
