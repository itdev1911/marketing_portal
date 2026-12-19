"""История статусов клиента и воронка конверсии."""
from datetime import datetime, timedelta, timezone as dt_tz
from importlib import import_module

import pytest
from django.apps import apps as django_apps

from apps.clients.funnel import build_funnel
from apps.clients.models import Client, ClientStatusChange

from .factories import make_campaign, make_client_record

pytestmark = pytest.mark.django_db

T0 = datetime(2026, 3, 1, 12, 0, tzinfo=dt_tz.utc)


def with_history(steps, manager=None, campaign=None, **kw):
    """Клиент с заданной историей [(статус, смещение_в_днях)] — для точных расчётов воронки."""
    kw.setdefault("email", f"c{Client.objects.count()}@x.ru")
    client = make_client_record(full_name=f"Клиент {Client.objects.count()}", manager=manager,
                                campaign=campaign, status=steps[-1][0], **kw)
    client.status_changes.all().delete()  # убираем автоматическую запись
    prev = ""
    for status, days in steps:
        ClientStatusChange.objects.create(client=client, from_status=prev, to_status=status,
                                          changed_at=T0 + timedelta(days=days))
        prev = status
    Client.objects.filter(pk=client.pk).update(created_at=T0 + timedelta(days=steps[0][1]))
    return client


# ---------- запись истории ----------

def test_history_created_with_client():
    c = make_client_record(status="contacted")
    ch = c.status_changes.get()
    assert (ch.from_status, ch.to_status, ch.changed_by) == ("", "contacted", None)


def test_history_written_on_status_change_only():
    c = make_client_record()
    c.full_name = "Другое имя"
    c.save()  # статус не менялся
    assert c.status_changes.count() == 1
    c.status = "applied"
    c.save()
    c.status = "applied"
    c.save()  # повторное сохранение без изменений
    changes = list(c.status_changes.all())
    assert [(x.from_status, x.to_status) for x in changes] == [("", "new"), ("new", "applied")]


def test_history_skips_query_when_status_not_updated():
    c = make_client_record()
    c.phone = "+7 900 000-00-00"
    c.save(update_fields=["phone"])
    assert c.status_changes.count() == 1


def test_history_records_user_from_request(manager_c, manager):
    camp = make_campaign(manager)
    manager_c.post("/clients/new/", {"full_name": "Иванов", "email": "i@x.ru", "source": "site",
                                     "status": "new", "campaign": camp.pk})
    client = Client.objects.get(full_name="Иванов")
    manager_c.post(f"/clients/{client.pk}/edit/", {"full_name": "Иванов", "email": "i@x.ru", "source": "site",
                                                   "status": "enrolled", "campaign": camp.pk})
    created, changed = list(client.status_changes.all())
    assert created.changed_by == manager and changed.changed_by == manager
    assert (changed.from_status, changed.to_status) == ("new", "enrolled")


def test_client_detail_shows_history(manager_c, manager):
    c = make_client_record(manager=manager)
    c.status = "contacted"
    c.save()
    html = manager_c.get(f"/clients/{c.pk}/").content.decode()
    assert "История статусов" in html and "Контакт установлен" in html and "Новый" in html
    assert str(c.status_changes.first()) .startswith(str(c))


def test_backfill_migration_creates_missing_history():
    migration = import_module("apps.clients.migrations.0003_backfill_status_history")
    a = make_client_record(status="applied")
    b = make_client_record(email="b@x.ru", full_name="Второй")
    ClientStatusChange.objects.filter(client=a).delete()
    migration.backfill(django_apps, None)
    migration.backfill(django_apps, None)  # повторный запуск не плодит дубли
    assert a.status_changes.get().to_status == "applied"
    assert b.status_changes.count() == 1


# ---------- воронка ----------

@pytest.fixture
def cohort(manager):
    with_history([("new", 0), ("contacted", 2), ("applied", 5), ("enrolled", 10)], manager)
    with_history([("new", 0), ("contacted", 4), ("rejected", 6)], manager)
    with_history([("new", 0)], manager)
    with_history([("applied", 1)], manager)  # сразу «Подал документы»: пропустил первые этапы


def test_funnel_counts_and_conversion(manager, cohort):
    f = build_funnel(manager)
    rows = {r["stage"]: r for r in f["rows"]}
    assert f["total"] == 4
    assert [r["reached"] for r in f["rows"]] == [4, 3, 2, 1]
    assert [r["conversion"] for r in f["rows"]] == [None, 75.0, 66.7, 50.0]
    assert [r["pct_total"] for r in f["rows"]] == [100.0, 75.0, 50.0, 25.0]
    assert rows["contacted"]["lost_from_prev"] == 1 and rows["new"]["lost_from_prev"] is None
    assert f["overall_conversion"] == 25.0


def test_funnel_durations(manager, cohort):
    f = build_funnel(manager)
    # Новый→Контакт: 2, 4 и 0 (пропуск этапа) дня; Контакт→Документы: 3 и 0; Документы→Зачислен: 5
    assert [r["avg_days_to_next"] for r in f["rows"]] == [2.0, 1.5, 5.0, None]
    assert f["rows"][0]["next_label"] == "Контакт установлен" and f["rows"][-1]["next_label"] is None
    assert f["avg_days_total"] == 10.0


def test_funnel_rejections(manager, cohort):
    f = build_funnel(manager)
    assert f["rejected"] == 1 and f["rejected_pct"] == 25.0
    assert f["lost"] == [{"label": "Контакт установлен", "n": 1}]


def test_funnel_period_and_campaign_filters(manager, cohort):
    camp = make_campaign(manager)
    with_history([("new", 40), ("contacted", 41)], manager, campaign=camp)
    all_ = build_funnel(manager)
    assert all_["total"] == 5
    early = build_funnel(manager, end=(T0 + timedelta(days=30)).date())
    assert early["total"] == 4
    late = build_funnel(manager, start=(T0 + timedelta(days=30)).date())
    assert late["total"] == 1 and [r["reached"] for r in late["rows"]] == [1, 1, 0, 0]
    assert build_funnel(manager, campaign=camp)["total"] == 1
    assert build_funnel(manager, start=T0.date() + timedelta(days=400))["total"] == 0


def test_funnel_empty_and_scoped(manager, manager2, admin):
    empty = build_funnel(manager)
    assert empty["total"] == 0 and empty["overall_conversion"] == 0 and empty["avg_days_total"] is None
    assert all(r["conversion"] is None or r["conversion"] == 0 for r in empty["rows"])
    with_history([("new", 0), ("contacted", 1)], manager2)
    assert build_funnel(manager)["total"] == 0  # чужие клиенты не учитываются
    assert build_funnel(admin)["total"] == 1


def test_funnel_without_history_uses_current_status(manager):
    c = with_history([("applied", 0)], manager)
    c.status_changes.all().delete()
    f = build_funnel(manager)
    assert [r["reached"] for r in f["rows"]] == [1, 1, 1, 0]


def test_funnel_rejected_without_stage(manager):
    with_history([("rejected", 0)], manager)
    f = build_funnel(manager)
    assert f["rejected"] == 1 and f["lost"] == [{"label": "Без этапа", "n": 1}]
    assert [r["reached"] for r in f["rows"]] == [0, 0, 0, 0]


def test_reopened_client_not_counted_as_rejected(manager):
    with_history([("new", 0), ("rejected", 1), ("contacted", 3)], manager)
    f = build_funnel(manager)
    assert f["rejected"] == 0 and [r["reached"] for r in f["rows"]] == [1, 1, 0, 0]


# ---------- страница ----------

def test_funnel_page(manager_c, manager, cohort):
    r = manager_c.get("/analytics/funnel/")
    html = r.content.decode()
    assert r.status_code == 200 and "Воронка конверсии клиентов" in html
    assert "75,0%" in html and "10,0 дн." in html and "Контакт установлен" in html  # русская локаль: запятая


def test_funnel_page_filters_and_validation(manager_c, manager, cohort):
    camp = make_campaign(manager)
    assert manager_c.get(f"/analytics/funnel/?campaign={camp.pk}").context["f"]["total"] == 0
    r = manager_c.get("/analytics/funnel/?date_from=2026-05-01&date_to=2026-01-01")
    assert r.status_code == 200 and "раньше" in r.content.decode()
    assert r.context["f"]["total"] == 4  # неверный фильтр игнорируется


def test_funnel_page_access(admin_c, client_c, anon, manager2_c, manager, cohort):
    assert admin_c.get("/analytics/funnel/").context["f"]["total"] == 4
    assert manager2_c.get("/analytics/funnel/").context["f"]["total"] == 0
    assert client_c.get("/analytics/funnel/").status_code == 403
    assert anon.get("/analytics/funnel/").status_code == 302


def test_funnel_campaign_choices_are_scoped(manager_c, manager2):
    foreign = make_campaign(manager2)
    r = manager_c.get(f"/analytics/funnel/?campaign={foreign.pk}")
    assert r.status_code == 200 and r.context["form"].errors.get("campaign")
