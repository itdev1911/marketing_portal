"""Журнал аудита, разделы админ-панели и резервное копирование."""
import sqlite3
from io import StringIO

import pytest
from django.core.management import call_command
from django.test import Client, RequestFactory

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import get_client_ip, log
from apps.core import backup
from apps.core.models import SystemSetting
from apps.storage.models import StoredFile
from django.core.files.uploadedfile import SimpleUploadedFile

from .factories import PASSWORD, make_campaign, make_user

pytestmark = pytest.mark.django_db

CAMPAIGN = {"name": "ДОД", "channel": "event", "status": "active", "budget": "1000", "spent": "1",
            "leads_count": "1", "start_date": "2026-02-01", "end_date": "2026-03-01"}


def actions():
    return list(AuditLog.objects.order_by("id").values_list("action", flat=True))


# ---------- журнал ----------

def test_no_audit_outside_requests(manager):
    make_campaign(manager)  # сигнал сработал, но запроса нет
    assert AuditLog.objects.count() == 0


def test_login_logout_and_failed_login(anon, manager):
    anon.post("/accounts/login/", {"username": manager.email, "password": "wrong"})
    anon.post("/accounts/login/", {"username": manager.email, "password": PASSWORD})
    anon.post("/accounts/logout/")
    assert actions() == ["login_failed", "login", "logout"]
    failed = AuditLog.objects.get(action="login_failed")
    assert failed.user is None and failed.object_repr == manager.email


def test_crud_is_logged_with_user_and_ip(manager_c, manager):
    AuditLog.objects.all().delete()  # force_login в фикстуре тоже записал вход
    manager_c.post("/campaigns/new/", CAMPAIGN, REMOTE_ADDR="10.1.2.3")
    c = manager_c.get("/campaigns/").context["object_list"][0]
    manager_c.post(f"/campaigns/{c.pk}/edit/", {**CAMPAIGN, "name": "ДОД v2"}, REMOTE_ADDR="10.1.2.3")
    manager_c.post(f"/campaigns/{c.pk}/delete/", REMOTE_ADDR="10.1.2.3")
    assert actions() == ["create", "update", "delete"]
    rec = AuditLog.objects.get(action="create")
    assert rec.user == manager and rec.object_type == "Рекламная кампания"
    assert rec.object_id == str(c.pk) and rec.ip_address == "10.1.2.3"
    assert AuditLog.objects.get(action="delete").object_repr == "ДОД v2"


def test_report_and_download_logged(manager_c):
    manager_c.post("/reports/new/", {"kind": "campaigns", "file_format": "xlsx"})
    from apps.reports.models import Report
    rep = Report.objects.get()
    manager_c.get(f"/reports/{rep.pk}/download/").close()
    manager_c.post("/files/upload/", {"title": "f", "file": SimpleUploadedFile("a.pdf", b"%PDF-1.4")})
    f = StoredFile.objects.get()
    manager_c.get(f"/files/{f.pk}/download/").close()
    got = actions()
    assert got.count("report") == 1 and got.count("download") == 2 and "create" in got


def test_last_login_update_is_not_logged_as_change(anon, manager):
    anon.post("/accounts/login/", {"username": manager.email, "password": PASSWORD})
    assert "update" not in actions()


def test_get_client_ip(settings):
    rf = RequestFactory()
    req = rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="203.0.113.5, 10.0.0.1")
    settings.TRUST_X_FORWARDED_FOR = False
    assert get_client_ip(req) == "10.0.0.1"
    settings.TRUST_X_FORWARDED_FOR = True
    assert get_client_ip(req) == "203.0.113.5"
    bad = rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="<script>")
    assert get_client_ip(bad) is None  # мусор в заголовке не попадает в БД
    assert get_client_ip(None) is None


def test_audit_failure_does_not_break_request(manager, monkeypatch):
    def boom(**kw):
        raise RuntimeError("db down")
    monkeypatch.setattr(AuditLog.objects, "create", boom)
    req = RequestFactory().get("/")
    req.user = manager
    assert log(req, "create") is None


def test_audit_log_is_read_only_in_admin(admin_c):
    assert admin_c.get("/admin/audit/auditlog/").status_code == 200
    assert admin_c.get("/admin/audit/auditlog/add/").status_code == 403


# ---------- разделы админ-панели ----------

SECTIONS = ["/admin/", "/admin/statistics/", "/admin/users/", "/admin/audit/", "/admin/backups/",
            "/admin/settings/", "/admin/accounts/user/", "/admin/campaigns/campaign/"]


@pytest.mark.parametrize("url", SECTIONS)
def test_admin_sections_open_for_admin(admin_c, url):
    assert admin_c.get(url).status_code == 200


@pytest.mark.parametrize("url", SECTIONS)
def test_admin_sections_closed_for_others(manager_c, client_c, anon, url):
    for c in (manager_c, client_c, anon):
        r = c.get(url)
        assert r.status_code == 302 and "/admin/login/" in r.url


def test_audit_filters(admin_c, manager, admin):
    c = Client()
    c.post("/accounts/login/", {"username": manager.email, "password": PASSWORD}, REMOTE_ADDR="10.1.2.3")
    c.post("/campaigns/new/", CAMPAIGN, REMOTE_ADDR="10.1.2.3")
    page = admin_c.get("/admin/audit/?action=create").context["page"]
    assert [r.action for r in page] == ["create"]
    assert len(admin_c.get("/admin/audit/?user=manager&ip=10.1.2.3").context["page"]) == 2
    assert len(admin_c.get("/admin/audit/?ip=not-an-ip").context["page"]) == 0
    assert len(admin_c.get("/admin/audit/?object_type=кампан").context["page"]) == 1
    # вход администратора (force_login), вход менеджера и создание кампании
    assert len(admin_c.get("/admin/audit/?date_from=2000-01-01&date_to=2999-01-01").context["page"]) == 3
    assert len(admin_c.get("/admin/audit/?date_from=2999-01-01").context["page"]) == 0
    assert admin_c.get("/admin/audit/?date_from=garbage").status_code == 200


def test_statistics_page(admin_c, manager_c):
    manager_c.get("/campaigns/")
    assert "Активность" in admin_c.get("/admin/statistics/").content.decode()


def test_user_management(admin_c, admin, client_user):
    admin_c.post("/admin/users/", {"user_id": client_user.pk, "action": "toggle_active"})
    client_user.refresh_from_db()
    assert not client_user.is_active
    assert not Client().login(email=client_user.email, password=PASSWORD)  # заблокированный не входит
    admin_c.post("/admin/users/", {"user_id": client_user.pk, "action": "toggle_active"})
    admin_c.post("/admin/users/", {"user_id": client_user.pk, "action": "set_role", "role": "manager"})
    client_user.refresh_from_db()
    assert client_user.is_active and client_user.role == "manager" and not client_user.is_staff
    admin_c.post("/admin/users/", {"user_id": client_user.pk, "action": "set_role", "role": "hacker"})
    client_user.refresh_from_db()
    assert client_user.role == "manager"  # неизвестная роль игнорируется
    assert "update" in actions()


def test_admin_cannot_lock_or_demote_self(admin_c, admin):
    admin_c.post("/admin/users/", {"user_id": admin.pk, "action": "toggle_active"})
    admin_c.post("/admin/users/", {"user_id": admin.pk, "action": "set_role", "role": "client"})
    admin.refresh_from_db()
    assert admin.is_active and admin.role == "admin"
    assert admin_c.post("/admin/users/", {"user_id": 99999, "action": "toggle_active"}).status_code == 302


def test_user_list_filters(admin_c, manager):
    html = admin_c.get("/admin/users/?q=manager&role=manager").content.decode()
    assert manager.email in html and "admin@example.com" not in html.split("<tbody>")[1]


def test_system_settings_edit(admin_c):
    s = SystemSetting.objects.create(key="contact_email", value="a@b.ru", description="Почта")
    assert "contact_email" in admin_c.get("/admin/settings/").content.decode()
    admin_c.post("/admin/settings/", {"form-TOTAL_FORMS": 1, "form-INITIAL_FORMS": 1, "form-MIN_NUM_FORMS": 0,
                                      "form-MAX_NUM_FORMS": 1000, "form-0-id": s.pk, "form-0-value": "new@b.ru"})
    s.refresh_from_db()
    assert s.value == "new@b.ru" and str(s) == "contact_email"


# ---------- резервные копии ----------

@pytest.fixture
def sqlite_file_db(settings, tmp_path):
    """Файловая SQLite-БД для проверки копирования (тестовая БД живёт в памяти)."""
    path = tmp_path / "src.sqlite3"
    con = sqlite3.connect(path)
    con.execute("create table t (x integer)")
    con.execute("insert into t values (42)")
    con.commit()
    con.close()
    settings.DATABASES = {"default": {**settings.DATABASES["default"], "NAME": str(path)}}
    return path


def test_create_backup_sqlite(sqlite_file_db, settings):
    p = backup.create_backup()
    assert backup.BACKUP_RE.match(p.name)
    con = sqlite3.connect(p)
    assert con.execute("select x from t").fetchone() == (42,)
    con.close()
    assert [n for n, _, _ in backup.list_backups()] == [p.name]


def test_backup_rotation_keeps_latest_and_foreign_files(settings):
    settings.BACKUP_DIR.mkdir(parents=True)
    for i in range(1, 6):
        (settings.BACKUP_DIR / f"backup_2026010{i}_030000.dump").write_bytes(b"x")
    (settings.BACKUP_DIR / "notes.txt").write_text("keep")
    backup.rotate(keep=2)
    assert sorted(p.name for p in settings.BACKUP_DIR.iterdir()) == [
        "backup_20260104_030000.dump", "backup_20260105_030000.dump", "notes.txt"]


def test_backup_command(sqlite_file_db):
    out = StringIO()
    call_command("backup_db", keep=3, stdout=out)
    assert "Резервная копия создана" in out.getvalue()


def test_backup_command_reports_errors(settings, monkeypatch):
    from django.core.management.base import CommandError
    monkeypatch.setattr("apps.core.backup.subprocess.run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    settings.DATABASES = {"default": {**settings.DATABASES["default"], "ENGINE": "django.db.backends.postgresql",
                                      "HOST": "h", "PORT": "5432", "USER": "u", "NAME": "n", "PASSWORD": "p"}}
    with pytest.raises(CommandError):
        call_command("backup_db")


def test_pg_dump_command_is_built_safely(settings, monkeypatch):
    seen = {}

    def fake_run(cmd, env, **kw):
        seen.update(cmd=cmd, env=env)
        open(cmd[cmd.index("-f") + 1], "wb").write(b"dump")
    monkeypatch.setattr("apps.core.backup.subprocess.run", fake_run)
    settings.DATABASES = {"default": {**settings.DATABASES["default"], "ENGINE": "django.db.backends.postgresql",
                                      "HOST": "db", "PORT": "5432", "USER": "u", "NAME": "n", "PASSWORD": "secret"}}
    p = backup.create_backup()
    assert p.suffix == ".dump" and seen["cmd"][0] == "pg_dump"
    assert "secret" not in " ".join(seen["cmd"]) and seen["env"]["PGPASSWORD"] == "secret"


def test_backup_admin_pages(admin_c, sqlite_file_db):
    assert admin_c.post("/admin/backups/").status_code == 302
    name = backup.list_backups()[0][0]
    r = admin_c.get(f"/admin/backups/download/{name}/")
    r.close()
    assert r.status_code == 200
    assert name in admin_c.get("/admin/backups/").content.decode()
    assert admin_c.get("/admin/backups/download/evil.txt/").status_code == 404
    assert admin_c.get("/admin/backups/download/..%2fsecret/").status_code == 404
    assert {"create", "download"} <= set(actions())


def test_backup_admin_error_message(admin_c, settings, monkeypatch):
    monkeypatch.setattr("apps.core.admin_views.create_backup",
                        lambda: (_ for _ in ()).throw(backup.BackupError("нет pg_dump")))
    r = admin_c.post("/admin/backups/", follow=True)
    assert "нет pg_dump" in r.content.decode()
