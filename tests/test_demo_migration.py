"""Миграция с демонстрационными данными (core.0002_demo_data) и общий модуль demo_data."""
from importlib import import_module

import pytest
from django.apps import apps as django_apps
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client as WebClient

from apps.accounts.models import User
from apps.campaigns.models import Campaign, Task
from apps.clients.funnel import build_funnel
from apps.clients.models import Client, ClientStatusChange
from apps.core import demo_data
from apps.feedback.models import Feedback
from apps.notifications.models import Notification
from apps.reports.models import ReportSchedule

from .factories import PASSWORD, make_campaign, make_user

migration = import_module("apps.core.migrations.0002_demo_data")


def counts():
    return {"users": User.objects.count(), "campaigns": Campaign.objects.count(), "tasks": Task.objects.count(),
            "clients": Client.objects.count(), "schedules": ReportSchedule.objects.count(),
            "feedback": Feedback.objects.count()}


EXPECTED = {"users": 4, "campaigns": 6, "tasks": 5, "clients": 7, "schedules": 1, "feedback": 2}


@pytest.mark.django_db
def test_test_database_starts_empty():
    """Миграция в тестах отключена (LOAD_DEMO_DATA=False): тестовая БД создаётся пустой."""
    assert not any(counts().values())


@pytest.mark.django_db
def test_load_demo_data_populates_everything():
    assert demo_data.load_demo_data(django_apps) is True
    assert counts() == EXPECTED
    assert Notification.objects.count() == 4
    assert ReportSchedule.objects.get().next_run_at is not None


@pytest.mark.django_db
def test_demo_users_can_log_in_with_documented_passwords():
    demo_data.load_demo_data(django_apps)
    for email, password, role in [("admin@example.com", "admin123", "admin"),
                                  ("manager@example.com", "manager123", "manager"),
                                  ("client@example.com", "client123", "client"),
                                  ("manager2@example.com", "manager2123", "manager")]:
        assert WebClient().login(email=email, password=password), email
        user = User.objects.get(email=email)
        assert user.role == role and user.is_staff == user.is_superuser == (role == "admin")


@pytest.mark.django_db
def test_load_is_idempotent_and_respects_existing_data():
    other = make_user("other@example.com")
    demo_data.load_demo_data(django_apps)
    demo_data.load_demo_data(django_apps)
    assert counts() == {**EXPECTED, "users": EXPECTED["users"] + 1}  # + посторонний пользователь
    assert User.objects.get(pk=other.pk).email == "other@example.com"
    assert Client.objects.get(full_name="Петрова Анна Сергеевна").status_changes.count() == 4


@pytest.mark.django_db
def test_existing_demo_account_keeps_its_password():
    """Если администратор уже сменил пароль демо-аккаунта, повторная загрузка его не сбрасывает."""
    admin = make_user("admin@example.com", "admin")
    demo_data.load_demo_data(django_apps)
    admin.refresh_from_db()
    assert admin.check_password(PASSWORD) and not admin.check_password("admin123")


@pytest.mark.django_db
def test_only_if_empty_does_not_touch_existing_installation(manager):
    make_campaign(manager, name="Моя кампания")
    assert demo_data.load_demo_data(django_apps, only_if_empty=True) is False
    assert Campaign.objects.count() == 1 and not Client.objects.exists()


@pytest.mark.django_db
def test_demo_data_is_consistent_with_analytics():
    demo_data.load_demo_data(django_apps)
    admin = User.objects.get(email="admin@example.com")
    funnel = build_funnel(admin)
    assert funnel["total"] == 7 and funnel["rejected"] == 1
    assert [r["reached"] for r in funnel["rows"]] == [7, 4, 2, 1]
    assert ClientStatusChange.objects.filter(client__full_name="Орлов Павел Николаевич").count() == 3
    manager = User.objects.get(email="manager@example.com")
    assert Campaign.objects.filter(manager=manager).count() == 5  # у второго менеджера своя, чужая
    assert Campaign.objects.get(name__startswith="Наружная").manager.email == "manager2@example.com"


# ---------- переключатель загрузки ----------

@pytest.mark.parametrize("flag,debug,expected", [
    ("", True, True), ("", False, False),        # по умолчанию — только в разработке
    ("True", False, True), ("1", False, True),   # явное включение (например, стенд для показа)
    ("False", True, False), ("0", True, False),  # явное выключение, даже в разработке
])
def test_enable_switch(monkeypatch, settings, flag, debug, expected):
    monkeypatch.setenv("LOAD_DEMO_DATA", flag)
    settings.DEBUG = debug
    assert migration.demo_data_enabled() is expected


@pytest.mark.django_db
def test_migration_function_does_nothing_when_disabled(monkeypatch, settings):
    monkeypatch.setenv("LOAD_DEMO_DATA", "")
    settings.DEBUG = False  # как на сервере
    migration.load(django_apps, None)
    assert not any(counts().values())


@pytest.mark.django_db
def test_migration_function_loads_in_development(monkeypatch, settings):
    monkeypatch.setenv("LOAD_DEMO_DATA", "")
    settings.DEBUG = True
    migration.load(django_apps, None)
    assert counts() == EXPECTED


@pytest.mark.django_db
def test_reverse_removes_only_demo_records():
    other = make_user("other@example.com")
    mine = make_campaign(other, name="Моя кампания")
    demo_data.load_demo_data(django_apps)
    migration.unload(django_apps, None)
    assert list(Campaign.objects.all()) == [mine]
    assert not Client.objects.exists() and not Task.objects.exists()
    assert not ReportSchedule.objects.exists() and not Feedback.objects.exists()
    assert list(User.objects.all()) == [other]  # демо-пользователи удалены, чужие остались


@pytest.mark.django_db
def test_reverse_does_not_fail_when_demo_account_owns_foreign_campaign():
    demo_data.load_demo_data(django_apps)
    manager = User.objects.get(email="manager@example.com")
    mine = make_campaign(manager, name="Кампания, созданная вручную")
    migration.unload(django_apps, None)  # PROTECT не должен ронять откат
    assert list(Campaign.objects.all()) == [mine]
    assert list(User.objects.all()) == [manager]


# ---------- реальный прогон миграции (исторические модели) ----------

@pytest.mark.django_db(transaction=True)
def test_migration_runs_forward_and_backward_on_historical_models(monkeypatch):
    """Миграция откатывается и применяется заново через MigrationExecutor — как при `migrate`."""
    monkeypatch.setenv("LOAD_DEMO_DATA", "True")

    def migrate_to(targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return MigrationExecutor(connection)

    executor = migrate_to([("core", "0001_initial")])  # откат демо-миграции
    assert not any(counts().values())
    leaf = executor.loader.graph.leaf_nodes()
    migrate_to(leaf)  # применение на исторических моделях
    assert counts() == EXPECTED
    admin = User.objects.get(email="admin@example.com")
    assert admin.check_password("admin123") and admin.is_superuser and admin.is_staff
    assert Client.objects.get(full_name="Иванов Иван Иванович").status_changes.count() == 3
    assert build_funnel(admin)["rows"][0]["reached"] == 7
    migrate_to([("core", "0001_initial")])  # и обратно: демо-записи исчезают
    assert not any(counts().values())
    migrate_to(leaf)
