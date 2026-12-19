"""CRUD кампаний, задач и клиентов (интеграционные тесты представлений)."""
import pytest

from apps.campaigns.models import Campaign, Task
from apps.clients.models import Client
from apps.notifications.models import Notification

from .factories import make_campaign, make_client_record

pytestmark = pytest.mark.django_db

CAMPAIGN = {"name": "ДОД 2026", "description": "x", "channel": "event", "status": "active",
            "budget": "50000", "spent": "1000", "leads_count": "10",
            "start_date": "2026-02-01", "end_date": "2026-03-01"}


def test_manager_creates_campaign_and_becomes_owner(manager_c, manager):
    r = manager_c.post("/campaigns/new/", CAMPAIGN)
    assert r.status_code == 302
    assert Campaign.objects.get().manager == manager


def test_manager_cannot_assign_campaign_to_other_user(manager_c, manager, manager2):
    manager_c.post("/campaigns/new/", {**CAMPAIGN, "manager": manager2.pk})
    assert Campaign.objects.get().manager == manager


def test_admin_chooses_manager(admin_c, manager):
    admin_c.post("/campaigns/new/", {**CAMPAIGN, "manager": manager.pk})
    assert Campaign.objects.get().manager == manager


def test_campaign_validation_errors(manager_c):
    r = manager_c.post("/campaigns/new/", {**CAMPAIGN, "end_date": "2026-01-01"})
    assert r.status_code == 200 and "раньше" in r.content.decode()
    r = manager_c.post("/campaigns/new/", {**CAMPAIGN, "spent": "999999"})
    assert r.status_code == 200 and Campaign.objects.count() == 0


def test_campaign_creation_notifies_owner_and_admins(admin_c, admin, manager):
    admin_c.post("/campaigns/new/", {**CAMPAIGN, "manager": manager.pk})
    assert Notification.objects.filter(user=manager, type="campaign").count() == 1
    assert not Notification.objects.filter(user=admin).exists()  # автору не приходит


def test_campaign_update_and_delete(manager_c, manager):
    c = make_campaign(manager)
    manager_c.post(f"/campaigns/{c.pk}/edit/", {**CAMPAIGN, "name": "Новое имя"})
    c.refresh_from_db()
    assert c.name == "Новое имя"
    assert manager_c.get(f"/campaigns/{c.pk}/delete/").status_code == 200  # страница подтверждения
    assert manager_c.post(f"/campaigns/{c.pk}/delete/").status_code == 302
    assert not Campaign.objects.exists()


def test_campaign_list_search_filter_pagination(manager_c, manager):
    for i in range(12):
        make_campaign(manager, name=f"Кампания {i:02d}", status="active" if i % 2 else "draft")
    assert manager_c.get("/campaigns/").context["page_obj"].paginator.num_pages == 2
    assert manager_c.get("/campaigns/?page=2").status_code == 200
    html = manager_c.get("/campaigns/?q=Кампания 03").content.decode()
    assert "Кампания 03" in html and "Кампания 04" not in html
    assert len(manager_c.get("/campaigns/?status=draft").context["object_list"]) == 6


def test_task_lifecycle_and_notification(manager_c, manager, admin):
    c = make_campaign(manager)
    r = manager_c.post(f"/campaigns/{c.pk}/tasks/new/",
                       {"title": "Баннер", "status": "todo", "priority": "high", "assignee": admin.pk})
    assert r.status_code == 302
    t = Task.objects.get()
    assert t.campaign == c and Notification.objects.filter(user=admin, type="task").count() == 1
    manager_c.post(f"/campaigns/tasks/{t.pk}/edit/", {"title": "Баннер 2", "status": "done", "priority": "low"})
    t.refresh_from_db()
    assert t.title == "Баннер 2" and t.status == "done"
    assert "Баннер 2" in manager_c.get(c.get_absolute_url()).content.decode()
    manager_c.post(f"/campaigns/tasks/{t.pk}/delete/")
    assert not Task.objects.exists()


def test_client_crud(manager_c, manager):
    camp = make_campaign(manager)
    r = manager_c.post("/clients/new/", {"full_name": "Иванов И.", "email": "i@x.ru", "phone": "+7 900 111-22-33",
                                         "source": "site", "status": "new", "campaign": camp.pk,
                                         "consent_given": "on"})
    assert r.status_code == 302
    k = Client.objects.get()
    assert k.manager == manager
    assert manager_c.get(f"/clients/{k.pk}/").status_code == 200
    manager_c.post(f"/clients/{k.pk}/edit/", {"full_name": "Иванов Иван", "email": "i@x.ru",
                                              "source": "site", "status": "applied"})
    k.refresh_from_db()
    assert k.status == "applied"
    assert "Иванов Иван" in manager_c.get("/clients/?q=Иванов").content.decode()
    assert "Иванов Иван" in manager_c.get("/clients/?status=applied").content.decode()
    assert manager_c.post(f"/clients/{k.pk}/delete/").status_code == 302
    assert not Client.objects.exists()


@pytest.mark.parametrize("data", [
    {"full_name": "Без контактов"},
    {"full_name": "Плохой телефон", "phone": "abc"},
])
def test_client_validation(manager_c, data):
    r = manager_c.post("/clients/new/", {"source": "site", "status": "new", **data})
    assert r.status_code == 200 and not Client.objects.exists()


def test_manager_cannot_attach_client_to_foreign_campaign(manager_c, manager2):
    foreign = make_campaign(manager2)
    r = manager_c.post("/clients/new/", {"full_name": "X", "email": "x@x.ru", "source": "site",
                                         "status": "new", "campaign": foreign.pk})
    assert r.status_code == 200 and not Client.objects.exists()


def test_admin_can_assign_client_manager(admin_c, manager):
    admin_c.post("/clients/new/", {"full_name": "X", "email": "x@x.ru", "source": "site",
                                   "status": "new", "manager": manager.pk})
    assert Client.objects.get().manager == manager


def test_client_pagination(manager_c, manager):
    for i in range(11):
        make_client_record(full_name=f"Клиент {i}", email=f"c{i}@x.ru", manager=manager)
    assert manager_c.get("/clients/").context["page_obj"].paginator.num_pages == 2
