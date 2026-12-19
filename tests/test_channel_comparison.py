"""Сравнение эффективности каналов за период."""
from datetime import date

import pytest

from apps.core.analytics import channel_comparison

from .factories import make_campaign

pytestmark = pytest.mark.django_db


@pytest.fixture
def channels(manager):
    # A: 10 дней (1–10 января), B: 10 дней (6–15 января)
    make_campaign(manager, name="A", channel="event", budget=1000, spent=500, leads_count=100,
                  start_date=date(2026, 1, 1), end_date=date(2026, 1, 10))
    make_campaign(manager, name="B", channel="social", budget=2000, spent=1000, leads_count=50,
                  start_date=date(2026, 1, 6), end_date=date(2026, 1, 15))


def by_label(result):
    return {r["label"]: r for r in result["rows"]}


def test_without_period_totals(manager, channels):
    res = channel_comparison(manager)
    rows = by_label(res)
    assert not res["prorated"] and not res["compare"]
    assert rows["Мероприятие / день открытых дверей"]["leads"] == 100
    assert rows["Социальные сети"]["cpl"] == 20.0
    assert res["total"]["leads"] == 150 and res["total"]["spent"] == 1500 and res["total"]["cpl"] == 10.0
    assert [r["leads"] for r in res["rows"]] == [100, 50]  # по убыванию обращений
    assert res["rows"][0]["pct"] == 100 and res["rows"][1]["pct"] == 50


def test_period_prorates_metrics_by_days(manager, channels):
    res = channel_comparison(manager, date(2026, 1, 1), date(2026, 1, 5))
    rows = by_label(res)
    assert res["prorated"] and list(rows) == ["Мероприятие / день открытых дверей"]  # B в период не попал
    a = rows["Мероприятие / день открытых дверей"]
    assert (a["budget"], a["spent"], a["leads"], a["cpl"]) == (500, 250, 50, 5.0)


def test_period_partial_overlap_and_open_ends(manager, channels):
    both = channel_comparison(manager, date(2026, 1, 6), date(2026, 1, 10))
    assert both["total"]["leads"] == 50 + 25
    only_start = channel_comparison(manager, start=date(2026, 1, 11))
    assert list(by_label(only_start)) == ["Социальные сети"] and only_start["total"]["leads"] == 25
    only_end = channel_comparison(manager, end=date(2026, 1, 1))
    assert only_end["total"]["leads"] == 10  # 1 день из 10 у кампании A


def test_period_without_campaigns(manager, channels):
    res = channel_comparison(manager, date(2030, 1, 1), date(2030, 2, 1))
    assert res["rows"] == [] and res["total"]["leads"] == 0 and res["total"]["cpl"] is None


def test_comparison_with_previous_period(manager, channels):
    res = channel_comparison(manager, date(2026, 1, 6), date(2026, 1, 10), compare=True)
    assert res["compare"] and res["prev_period"] == (date(2026, 1, 1), date(2026, 1, 5))
    rows = by_label(res)
    a, b = rows["Мероприятие / день открытых дверей"], rows["Социальные сети"]
    assert (a["leads"], a["prev_leads"], a["leads_delta"], a["cpl"], a["prev_cpl"], a["cpl_delta"]) == \
           (50, 50, 0.0, 5.0, 5.0, 0.0)
    assert (b["leads"], b["prev_leads"], b["leads_delta"], b["cpl"], b["prev_cpl"], b["cpl_delta"]) == \
           (25, 0, None, 20.0, None, None)  # раньше канала не было — процент не считается
    t = res["total"]
    assert (t["leads"], t["prev_leads"], t["leads_delta"]) == (75, 50, 50.0)


def test_comparison_includes_channel_present_only_before(manager, channels):
    res = channel_comparison(manager, date(2026, 1, 11), date(2026, 1, 15), compare=True)
    a = by_label(res)["Мероприятие / день открытых дверей"]
    assert a["leads"] == 0 and a["prev_leads"] == 50 and a["leads_delta"] == -100.0


def test_compare_ignored_without_both_dates(manager, channels):
    assert not channel_comparison(manager, date(2026, 1, 1), None, compare=True)["compare"]


def test_scoped_to_own_campaigns(manager, manager2, admin, channels):
    make_campaign(manager2, name="Чужая", channel="seo", leads_count=999, spent=1,
                  start_date=date(2026, 1, 1), end_date=date(2026, 1, 10))
    assert channel_comparison(manager)["total"]["leads"] == 150
    assert channel_comparison(admin)["total"]["leads"] == 150 + 999


# ---------- страница ----------

def test_analytics_page_period_and_compare(manager_c, channels):
    r = manager_c.get("/analytics/?date_from=2026-01-06&date_to=2026-01-10&compare=on")
    html = r.content.decode()
    assert r.status_code == 200
    assert "Сравнение с 01.01.2026 — 05.01.2026" in html and "+50.0%" in html
    assert "пропорционально" in html


def test_analytics_page_without_filter(manager_c, channels):
    r = manager_c.get("/analytics/")
    assert r.status_code == 200 and "За всё время" in r.content.decode()
    assert r.context["ch"]["total"]["leads"] == 150


@pytest.mark.parametrize("query,message", [
    ("date_from=2026-02-01&date_to=2026-01-01", "раньше"),
    ("compare=on", "обе даты"),
    ("compare=on&date_from=2026-01-01", "обе даты"),
])
def test_analytics_page_invalid_filter(manager_c, channels, query, message):
    r = manager_c.get(f"/analytics/?{query}")
    assert r.status_code == 200 and message in r.content.decode()
    assert not r.context["ch"]["prorated"] and r.context["ch"]["total"]["leads"] == 150


def test_analytics_page_access(client_c, anon):
    assert client_c.get("/analytics/?date_from=2026-01-01").status_code == 403
    assert anon.get("/analytics/").status_code == 302


def test_analytics_empty_period_message(manager_c, channels):
    html = manager_c.get("/analytics/?date_from=2030-01-01&date_to=2030-02-01").content.decode()
    assert "Нет данных за выбранный период" in html
