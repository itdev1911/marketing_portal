"""Дашборды, аналитика, уведомления и обратная связь."""
import pytest
from django.core.cache import cache

from apps.campaigns.models import Task
from apps.core import analytics
from apps.feedback.models import Feedback
from apps.notifications.models import Notification

from .factories import make_campaign, make_client_record

pytestmark = pytest.mark.django_db


@pytest.fixture
def data(manager, manager2):
    a = make_campaign(manager, name="ДОД", channel="event", budget=50000, spent=20000, leads_count=40)
    make_campaign(manager, name="Соцсети", channel="social", budget=10000, spent=5000, leads_count=10)
    make_campaign(manager2, name="Чужая", channel="seo", budget=999000, spent=1000, leads_count=1)
    Task.objects.create(campaign=a, title="Просрочена", assignee=manager, due_date="2020-01-01")
    make_client_record(full_name="Иванов", campaign=a, manager=manager, status="enrolled")
    make_client_record(full_name="Петров", email="p@x.ru", campaign=a, manager=manager)


def test_home_for_each_role(anon, admin_c, manager_c, client_c, data):
    for c in (anon, admin_c, manager_c, client_c):
        assert c.get("/").status_code == 200
    assert "Дашборд" in manager_c.get("/").content.decode()
    assert "Личный кабинет" in client_c.get("/").content.decode()


def test_manager_dashboard_numbers(manager, data):
    d = analytics.staff_dashboard(manager)
    assert d["campaigns_total"] == 2 and d["budget"] == 60000 and d["leads"] == 50
    assert d["avg_cpl"] == 500 and d["overdue_tasks"] == 1 and len(d["my_tasks"]) == 1
    assert d["clients_total"] == 2 and d["conversion"] == 50.0 and "system" not in d


def test_admin_dashboard_has_system_and_all_data(admin, data):
    d = analytics.staff_dashboard(admin)
    assert d["campaigns_total"] == 3 and d["budget"] == 1059000
    assert d["system"]["users"] >= 3


def test_manager_page_hides_foreign_budget(manager_c, data):
    html = manager_c.get("/").content.decode()
    assert "999000" not in html and "1059000" not in html


def test_empty_dashboard_does_not_fail(manager):
    d = analytics.staff_dashboard(manager)
    assert d["campaigns_total"] == 0 and d["avg_cpl"] == 0 and d["conversion"] == 0


def test_client_dashboard_has_no_finance(client_c, data):
    html = client_c.get("/").content.decode()
    assert "ДОД" in html and "Бюджет" not in html


def test_client_dashboard_with_profile(client_c, client_user):
    make_client_record(full_name="Клим", user=client_user, program="Менеджмент")
    assert "Менеджмент" in client_c.get("/").content.decode()


def test_analytics_by_channel_and_top(manager, data):
    a = analytics.analytics(manager)
    assert [r["label"] for r in a["by_channel"]][0].startswith("Мероприятие")
    assert a["by_channel"][0]["leads"] == 40 and a["by_channel"][0]["cpl"] == 500
    assert [c.name for c in a["top_campaigns"]] == ["ДОД", "Соцсети"]
    assert a["monthly_clients"][0]["n"] == 2


def test_analytics_page_access(manager_c, admin_c, client_c, data):
    assert manager_c.get("/analytics/").status_code == 200
    assert admin_c.get("/analytics/").status_code == 200
    assert client_c.get("/analytics/").status_code == 403


def test_dashboard_is_cached(manager, data):
    first = analytics.staff_dashboard(manager)["campaigns_total"]
    make_campaign(manager, name="Новая")
    assert analytics.staff_dashboard(manager)["campaigns_total"] == first  # из кэша
    cache.clear()
    assert analytics.staff_dashboard(manager)["campaigns_total"] == first + 1


# ---------- уведомления ----------

def test_notifications_page_and_badge(manager_c, manager):
    Notification.objects.create(user=manager, type="system", message="Тестовое уведомление")
    assert "Тестовое уведомление" in manager_c.get("/notifications/").content.decode()
    assert 'class="badge"' in manager_c.get("/campaigns/").content.decode()


def test_mark_notification_read(manager_c, admin_c, manager):
    n = Notification.objects.create(user=manager, type="system", message="x")
    assert admin_c.post(f"/notifications/{n.pk}/read/").status_code == 404  # чужое
    assert manager_c.post(f"/notifications/{n.pk}/read/").status_code == 302
    n.refresh_from_db()
    assert n.is_read
    n2 = Notification.objects.create(user=manager, type="system", message="y")
    manager_c.post("/notifications/read-all/")
    n2.refresh_from_db()
    assert n2.is_read
    assert manager_c.get(f"/notifications/{n.pk}/read/").status_code == 405  # только POST


# ---------- обратная связь ----------

FB = {"name": "Аня", "email": "a@x.ru", "subject": "Вопрос", "message": "Когда день открытых дверей?"}


def test_feedback_submit(anon):
    assert anon.get("/feedback/").status_code == 200
    assert 'class="hp"' in anon.get("/feedback/").content.decode()
    assert anon.post("/feedback/", FB).status_code == 302
    f = Feedback.objects.get()
    assert f.status == "new" and f.email == "a@x.ru" and str(f) == "Вопрос (a@x.ru)"


def test_feedback_prefills_for_authenticated(manager_c, manager):
    assert manager.email in manager_c.get("/feedback/").content.decode()


def test_feedback_honeypot_blocks_bots(anon):
    r = anon.post("/feedback/", {**FB, "website": "http://spam.example"})
    assert r.status_code == 302 and not Feedback.objects.exists()  # бот не видит отказа


@pytest.mark.parametrize("override", [{"message": "abc"}, {"email": "bad"}, {"subject": ""}, {"message": "x" * 3001}])
def test_feedback_validation(anon, override):
    assert anon.post("/feedback/", {**FB, **override}).status_code == 200
    assert not Feedback.objects.exists()


def test_feedback_too_many_links(anon):
    msg = "http://a.ru http://b.ru http://c.ru http://d.ru"
    assert anon.post("/feedback/", {**FB, "message": msg}).status_code == 200


def test_feedback_rate_limit(anon):
    for _ in range(8):
        anon.post("/feedback/", FB)
    assert Feedback.objects.count() == 5
