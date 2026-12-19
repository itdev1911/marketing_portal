"""Разграничение доступа: менеджер не видит чужие кампании, клиент не видит бюджет и т.д."""
import pytest

from apps.campaigns.access import campaigns_for, tasks_for
from apps.campaigns.models import Task
from apps.clients.access import clients_for

from .factories import make_campaign, make_client_record

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(manager, manager2):
    mine = make_campaign(manager, name="Моя кампания", budget=77777)
    foreign = make_campaign(manager2, name="Чужая кампания", budget=88888)
    draft = make_campaign(manager, name="Секретный черновик", status="draft", budget=55555)
    return mine, foreign, draft


def test_campaign_visibility_by_role(world, admin, manager, client_user):
    mine, foreign, draft = world
    assert set(campaigns_for(admin)) == {mine, foreign, draft}
    assert set(campaigns_for(manager)) == {mine, draft}
    assert set(campaigns_for(client_user)) == {mine, foreign}  # без черновиков


def test_manager_does_not_see_foreign_campaign_in_list(world, manager_c):
    html = manager_c.get("/campaigns/").content.decode()
    assert "Моя кампания" in html and "Чужая кампания" not in html


def test_manager_gets_404_on_foreign_campaign(world, manager_c):
    _, foreign, _ = world
    assert manager_c.get(f"/campaigns/{foreign.pk}/").status_code == 404
    assert manager_c.get(f"/campaigns/{foreign.pk}/edit/").status_code == 404
    assert manager_c.post(f"/campaigns/{foreign.pk}/delete/").status_code == 404


def test_admin_sees_everything(world, admin_c):
    _, foreign, _ = world
    assert admin_c.get(f"/campaigns/{foreign.pk}/").status_code == 200


def test_client_does_not_see_budget(world, client_c):
    mine, _, _ = world
    for url in ("/campaigns/", f"/campaigns/{mine.pk}/"):
        html = client_c.get(url).content.decode()
        assert "Моя кампания" in html
        assert "Бюджет" not in html and "77777" not in html and "Расход" not in html


def test_client_does_not_see_drafts(world, client_c):
    _, _, draft = world
    assert "Секретный черновик" not in client_c.get("/campaigns/").content.decode()
    assert client_c.get(f"/campaigns/{draft.pk}/").status_code == 404


def test_staff_sees_budget(world, manager_c):
    mine, _, _ = world
    assert "77777" in manager_c.get(f"/campaigns/{mine.pk}/").content.decode()


def test_client_cannot_modify_campaigns(world, client_c):
    mine, _, _ = world
    assert client_c.get("/campaigns/new/").status_code == 403
    assert client_c.get(f"/campaigns/{mine.pk}/edit/").status_code == 403
    assert client_c.post(f"/campaigns/{mine.pk}/delete/").status_code == 403
    assert client_c.get(f"/campaigns/{mine.pk}/tasks/new/").status_code == 403


def test_client_does_not_see_tasks(world, client_c, client_user):
    mine, _, _ = world
    Task.objects.create(campaign=mine, title="Внутренняя задача")
    assert "Внутренняя задача" not in client_c.get(f"/campaigns/{mine.pk}/").content.decode()
    assert not tasks_for(client_user).exists()


def test_anonymous_redirected_to_login(anon):
    for url in ("/campaigns/", "/clients/", "/reports/", "/files/", "/notifications/", "/analytics/"):
        r = anon.get(url)
        assert r.status_code == 302 and "/accounts/login/" in r.url


def test_tasks_isolated_between_managers(world, manager_c, manager2):
    _, foreign, _ = world
    t = Task.objects.create(campaign=foreign, title="чужая")
    assert manager_c.get(f"/campaigns/tasks/{t.pk}/edit/").status_code == 404
    assert manager_c.post(f"/campaigns/tasks/{t.pk}/delete/").status_code == 404
    assert manager_c.get(f"/campaigns/{foreign.pk}/tasks/new/").status_code == 404


def test_client_base_visibility(manager, manager2, admin, client_user):
    own = make_client_record(full_name="Свой", manager=manager)
    via_campaign = make_client_record(full_name="С моей кампании", campaign=make_campaign(manager))
    foreign = make_client_record(full_name="Чужой", manager=manager2)
    assert set(clients_for(manager)) == {own, via_campaign}
    assert foreign in clients_for(admin)
    assert not clients_for(client_user).exists()


def test_clients_section_closed_for_client_role(client_c, manager2, manager_c):
    foreign = make_client_record(manager=manager2)
    assert client_c.get("/clients/").status_code == 403
    assert manager_c.get(f"/clients/{foreign.pk}/").status_code == 404
    assert manager_c.post(f"/clients/{foreign.pk}/delete/").status_code == 404
