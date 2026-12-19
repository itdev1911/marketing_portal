"""Команда демонстрационных данных."""
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import User
from apps.campaigns.models import Campaign
from apps.clients.funnel import build_funnel
from apps.clients.models import Client
from apps.reports.models import ReportSchedule

pytestmark = pytest.mark.django_db


def test_seed_demo_data_is_idempotent(settings):
    settings.DEBUG = True
    call_command("create_test_users")
    call_command("seed_demo_data")
    call_command("seed_demo_data")
    assert Campaign.objects.count() == 6
    assert Client.objects.filter(campaign__isnull=False).count() == 6
    assert ReportSchedule.objects.count() == 1 and ReportSchedule.objects.get().next_run_at is not None
    petrova = Client.objects.get(full_name="Петрова Анна Сергеевна")
    assert petrova.status_changes.count() == 4  # повторный запуск историю не дублирует


def test_seed_history_feeds_the_funnel(settings):
    settings.DEBUG = True
    call_command("create_test_users")
    call_command("seed_demo_data")
    funnel = build_funnel(User.objects.get(email="admin@example.com"))
    # 6 демо-клиентов + профиль тестового клиента из create_test_users
    assert funnel["total"] == 7 and funnel["rejected"] == 1
    assert [r["reached"] for r in funnel["rows"]] == [7, 4, 2, 1]
    assert funnel["avg_days_total"] == 24.0  # Петрова: 45 -> 21 дней назад


def test_seed_requires_test_users_and_debug(settings):
    settings.DEBUG = True
    with pytest.raises(CommandError):
        call_command("seed_demo_data")
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("seed_demo_data")
