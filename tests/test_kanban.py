"""Канбан-доска задач."""
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.campaigns.models import Task

from .factories import make_campaign

pytestmark = pytest.mark.django_db


@pytest.fixture
def tasks(manager, manager2, admin):
    mine = make_campaign(manager, name="Моя")
    foreign = make_campaign(manager2, name="Чужая")
    t1 = Task.objects.create(campaign=mine, title="Сверстать баннер", status="todo", assignee=manager)
    t2 = Task.objects.create(campaign=mine, title="Запустить рекламу", status="in_progress", assignee=admin)
    t3 = Task.objects.create(campaign=mine, title="Подвести итоги", status="done")
    t4 = Task.objects.create(campaign=foreign, title="Чужая задача", status="todo")
    return t1, t2, t3, t4


def board_titles(response):
    return {col["status"]: [t.title for t in col["tasks"]] for col in response.context["columns"]}


def test_board_groups_tasks_by_status(manager_c, tasks):
    r = manager_c.get("/campaigns/tasks/board/")
    assert r.status_code == 200
    assert board_titles(r) == {"todo": ["Сверстать баннер"], "in_progress": ["Запустить рекламу"],
                               "done": ["Подвести итоги"]}


def test_board_is_scoped_by_role(manager_c, admin_c, client_c, anon, tasks):
    assert "Чужая задача" not in str(board_titles(manager_c.get("/campaigns/tasks/board/")))
    assert "Чужая задача" in str(board_titles(admin_c.get("/campaigns/tasks/board/")))
    assert client_c.get("/campaigns/tasks/board/").status_code == 403
    r = anon.get("/campaigns/tasks/board/")
    assert r.status_code == 302 and "/accounts/login/" in r.url


def test_board_filters(manager_c, manager, tasks):
    t1, t2, t3, t4 = tasks
    mine = board_titles(manager_c.get("/campaigns/tasks/board/?mine=1"))
    assert mine == {"todo": ["Сверстать баннер"], "in_progress": [], "done": []}
    by_campaign = manager_c.get(f"/campaigns/tasks/board/?campaign={t1.campaign_id}")
    assert sum(len(v) for v in board_titles(by_campaign).values()) == 3
    assert manager_c.get("/campaigns/tasks/board/?campaign=abc").status_code == 200  # мусор игнорируется


def test_board_page_contains_drag_markup_and_script(manager_c, tasks):
    html = manager_c.get("/campaigns/tasks/board/").content.decode()
    assert 'draggable="true"' in html and 'id="board"' in html and "js/board.js" in html
    assert "/campaigns/tasks/0/move/" in html
    js = (Path(settings.BASE_DIR) / "static" / "js" / "board.js").read_text(encoding="utf-8")
    assert "dragstart" in js and "drop" in js and "X-CSRFToken" in js


def test_move_changes_status(manager_c, tasks):
    t1 = tasks[0]
    r = manager_c.post(f"/campaigns/tasks/{t1.pk}/move/", {"status": "done"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "status": "done", "label": "Выполнена"}
    t1.refresh_from_db()
    assert t1.status == "done"
    assert AuditLog.objects.filter(action="update", object_type="Задача", object_id=str(t1.pk)).exists()


def test_move_rejects_bad_status_and_wrong_method(manager_c, tasks):
    t1 = tasks[0]
    assert manager_c.post(f"/campaigns/tasks/{t1.pk}/move/", {"status": "hacked"}).status_code == 400
    assert manager_c.post(f"/campaigns/tasks/{t1.pk}/move/", {}).status_code == 400
    assert manager_c.get(f"/campaigns/tasks/{t1.pk}/move/").status_code == 405
    t1.refresh_from_db()
    assert t1.status == "todo"


def test_move_access_control(manager_c, manager2_c, client_c, anon, tasks):
    t1 = tasks[0]
    assert manager2_c.post(f"/campaigns/tasks/{t1.pk}/move/", {"status": "done"}).status_code == 404
    assert client_c.post(f"/campaigns/tasks/{t1.pk}/move/", {"status": "done"}).status_code == 403
    assert anon.post(f"/campaigns/tasks/{t1.pk}/move/", {"status": "done"}).status_code == 302
    t1.refresh_from_db()
    assert t1.status == "todo"


def test_move_requires_csrf_token(manager, tasks):
    c = Client(enforce_csrf_checks=True)
    c.force_login(manager)
    t1 = tasks[0]
    assert c.post(f"/campaigns/tasks/{t1.pk}/move/", {"status": "done"}).status_code == 403
    token = c.get("/campaigns/tasks/board/").context["csrf_token"]
    r = c.post(f"/campaigns/tasks/{t1.pk}/move/", {"status": "done"}, HTTP_X_CSRFTOKEN=str(token))
    assert r.status_code == 200


def test_overdue_flag(manager):
    camp = make_campaign(manager)
    past = timezone.localdate() - timedelta(days=1)
    assert Task.objects.create(campaign=camp, title="a", due_date=past).is_overdue
    assert not Task.objects.create(campaign=camp, title="b", due_date=past, status="done").is_overdue
    assert not Task.objects.create(campaign=camp, title="c").is_overdue
    assert not Task.objects.create(campaign=camp, title="d", due_date=timezone.localdate()).is_overdue


def test_campaign_page_links_to_board(manager_c, manager):
    camp = make_campaign(manager)
    assert f"/campaigns/tasks/board/?campaign={camp.pk}" in manager_c.get(camp.get_absolute_url()).content.decode()
