"""Шаблоны отчётов по расписанию."""
from datetime import date, datetime, timedelta
from io import StringIO
from zoneinfo import ZoneInfo

import openpyxl
import pytest
from django.core.management import call_command

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.notifications.models import Notification
from apps.reports.models import Report, ReportSchedule
from apps.reports.scheduling import compute_next_run, report_period, run_due_schedules, run_schedule

from .factories import make_campaign, make_user

pytestmark = pytest.mark.django_db

MSK = ZoneInfo("Europe/Moscow")


def at(y, m, d, h=0, minute=0):
    return datetime(y, m, d, h, minute, tzinfo=MSK)


def make_schedule(owner, **kw):
    data = dict(name="Еженедельная эффективность", kind="efficiency", file_format="xlsx",
                frequency="weekly", weekday=0, run_hour=8, owner=owner)
    data.update(kw)
    return ReportSchedule.objects.create(**data)


# ---------- расчёт времени ----------

@pytest.mark.parametrize("now,expected", [
    (at(2026, 3, 2, 7), at(2026, 3, 2, 8)),        # сегодня ещё не наступило
    (at(2026, 3, 2, 8), at(2026, 3, 3, 8)),        # ровно в момент запуска -> завтра
    (at(2026, 3, 2, 23, 30), at(2026, 3, 3, 8)),
])
def test_next_run_daily(manager, now, expected):
    assert compute_next_run(make_schedule(manager, frequency="daily"), now) == expected


@pytest.mark.parametrize("now,expected", [
    (at(2026, 3, 4, 10), at(2026, 3, 9, 8)),       # среда -> ближайший понедельник
    (at(2026, 3, 2, 7), at(2026, 3, 2, 8)),        # понедельник, до часа запуска
    (at(2026, 3, 2, 9), at(2026, 3, 9, 8)),        # понедельник, час уже прошёл
    (at(2026, 3, 8, 12), at(2026, 3, 9, 8)),       # воскресенье
])
def test_next_run_weekly(manager, now, expected):
    assert compute_next_run(make_schedule(manager, weekday=0), now) == expected


@pytest.mark.parametrize("now,expected", [
    (at(2026, 3, 10), at(2026, 3, 15, 8)),
    (at(2026, 3, 20), at(2026, 4, 15, 8)),
    (at(2026, 12, 20), at(2027, 1, 15, 8)),         # переход через год
])
def test_next_run_monthly(manager, now, expected):
    assert compute_next_run(make_schedule(manager, frequency="monthly", day_of_month=15), now) == expected


@pytest.mark.parametrize("freq,today,expected", [
    ("daily", date(2026, 3, 10), (date(2026, 3, 9), date(2026, 3, 9))),
    ("weekly", date(2026, 3, 10), (date(2026, 3, 3), date(2026, 3, 9))),
    ("monthly", date(2026, 3, 10), (date(2026, 2, 1), date(2026, 2, 28))),
    ("monthly", date(2026, 1, 5), (date(2025, 12, 1), date(2025, 12, 31))),
    ("monthly", date(2024, 3, 1), (date(2024, 2, 1), date(2024, 2, 29))),   # високосный год
])
def test_report_period(freq, today, expected):
    assert report_period(freq, today) == expected


def test_schedule_text_and_defaults(manager):
    assert make_schedule(manager, weekday=4).schedule_text == "Еженедельно, пятница, 08:00"
    assert make_schedule(manager, frequency="daily", run_hour=6).schedule_text == "Ежедневно, 06:00"
    s = make_schedule(manager, frequency="monthly", day_of_month=3)
    assert s.schedule_text == "Ежемесячно, 3-го числа, 08:00" and str(s) == s.name
    assert s.next_run_at is None  # ставится при сохранении через форму/reschedule
    s.reschedule()
    assert s.next_run_at > at(2020, 1, 1)
    s.is_active = False
    s.reschedule()
    assert s.next_run_at is None


# ---------- выполнение ----------

def test_run_schedule_creates_report_notifies_and_emails(admin, manager, mailoutbox):
    make_campaign(manager, name="Кампания", spent=500, leads_count=50)
    s = make_schedule(admin)
    s.recipients.set([admin, manager])
    now = at(2026, 3, 9, 8, 5)
    report = run_schedule(s, now)

    assert report and report.created_by == admin and report.file_format == "xlsx"
    assert report.title == "Еженедельная эффективность: 02.03.2026 — 08.03.2026"
    assert Notification.objects.filter(type="report", user__in=[admin, manager]).count() == 2
    assert len(mailoutbox) == 1
    mail = mailoutbox[0]
    assert sorted(mail.to) == sorted([admin.email, manager.email]) and "Еженедельная" in mail.subject
    name, content, _ = mail.attachments[0]
    assert name.endswith(".xlsx") and content[:2] == b"PK"
    s.refresh_from_db()
    assert s.last_status == "Успешно" and s.last_run_at == now and s.next_run_at == at(2026, 3, 16, 8)
    log = AuditLog.objects.get(action="report")
    assert log.user == admin and log.object_id == str(report.pk)


def test_recipients_default_to_owner_and_email_can_be_off(manager, mailoutbox):
    s = make_schedule(manager, send_email=False)
    assert run_schedule(s, at(2026, 3, 9, 8))
    assert len(mailoutbox) == 0
    assert list(Notification.objects.values_list("user", flat=True)) == [manager.pk]


def test_inactive_recipients_are_skipped(admin, manager, mailoutbox):
    manager.is_active = False
    manager.save()
    s = make_schedule(admin)
    s.recipients.set([admin, manager])
    run_schedule(s, at(2026, 3, 9, 8))
    assert mailoutbox[0].to == [admin.email]


def test_manager_report_contains_only_own_data(manager, manager2):
    make_campaign(manager, name="Моя", leads_count=10)
    make_campaign(manager2, name="Чужая", leads_count=99)
    report = run_schedule(make_schedule(manager, kind="campaigns"), at(2026, 3, 9, 8))
    names = [row[0].value for row in openpyxl.load_workbook(report.file.path)["Данные"].iter_rows(min_row=2)]
    # период — прошлая неделя, кампании 2026-02-01…2026-03-01 в неё не попадают: проверяем без периода ниже
    assert "Чужая" not in names
    report = run_schedule(make_schedule(manager, kind="campaigns", frequency="monthly"), at(2026, 3, 10, 8))
    names = [row[0].value for row in openpyxl.load_workbook(report.file.path)["Данные"].iter_rows(min_row=2)]
    assert names == ["Моя"]  # прошлый месяц — февраль; чужая кампания не попала


def test_docx_schedule(manager):
    report = run_schedule(make_schedule(manager, file_format="docx", frequency="daily"), at(2026, 3, 9, 8))
    assert report.file_format == "docx" and report.file.name.endswith(".docx")


def test_mail_failure_keeps_report(manager, monkeypatch):
    def boom(self, fail_silently=False):
        raise OSError("smtp недоступен")
    monkeypatch.setattr("django.core.mail.EmailMessage.send", boom)
    s = make_schedule(manager)
    report = run_schedule(s, at(2026, 3, 9, 8))
    s.refresh_from_db()
    assert report and Report.objects.count() == 1
    assert "письмо не отправлено" in s.last_status and "smtp недоступен" in s.last_status


@pytest.mark.parametrize("make_owner", [
    lambda: make_user("off@example.com", User.Role.MANAGER, is_active=False),
    lambda: make_user("cl@example.com", User.Role.CLIENT),
])
def test_invalid_owner_is_reported_not_raised(make_owner):
    s = make_schedule(make_owner())
    assert run_schedule(s, at(2026, 3, 9, 8)) is None
    s.refresh_from_db()
    assert s.last_status.startswith("Ошибка") and s.next_run_at == at(2026, 3, 16, 8)
    assert Report.objects.count() == 0


def test_due_schedules_selection(manager, admin):
    now = at(2026, 3, 9, 9)
    due = make_schedule(manager, name="Просрочено")
    due.next_run_at = now - timedelta(hours=1)
    due.save()
    future = make_schedule(manager, name="Будущее")
    future.next_run_at = now + timedelta(hours=5)
    future.save()
    off = make_schedule(manager, name="Выключено", is_active=False)
    off.next_run_at = now - timedelta(hours=1)
    off.save()
    results = run_due_schedules(now)
    assert [s.name for s, _ in results] == ["Просрочено"]
    assert run_due_schedules(now) == []  # после запуска расписание уходит вперёд


def run_command():
    out = StringIO()
    call_command("run_scheduled_reports", stdout=out)
    return out.getvalue()


def test_management_command(manager):
    assert "Нет расписаний к запуску" in run_command()
    s = make_schedule(manager, name="Из команды")
    s.next_run_at = datetime(2020, 1, 1, tzinfo=MSK)
    s.save()
    out = run_command()
    assert "Из команды" in out and "Успешно" in out and Report.objects.count() == 1
    bad = make_schedule(make_user("c@example.com", User.Role.CLIENT), name="Сбойное")
    bad.next_run_at = datetime(2020, 1, 1, tzinfo=MSK)
    bad.save()
    assert "Ошибка" in run_command()


# ---------- интерфейс ----------

FORM = {"name": "Недельный отчёт", "kind": "campaigns", "file_format": "xlsx", "frequency": "weekly",
        "weekday": 0, "day_of_month": 1, "run_hour": 8, "send_email": "on", "is_active": "on"}


def test_create_schedule_sets_owner_and_next_run(manager_c, manager):
    r = manager_c.post("/reports/schedules/new/", FORM)
    assert r.status_code == 302
    s = ReportSchedule.objects.get()
    assert s.owner == manager and s.next_run_at is not None
    assert "Недельный отчёт" in manager_c.get("/reports/schedules/").content.decode()


@pytest.mark.parametrize("override", [{"run_hour": 25}, {"day_of_month": 31}, {"day_of_month": 0},
                                      {"frequency": "yearly"}, {"name": ""}])
def test_schedule_validation(manager_c, override):
    assert manager_c.post("/reports/schedules/new/", {**FORM, **override}).status_code == 200
    assert not ReportSchedule.objects.exists()


def test_recipient_choices_are_restricted(manager_c, manager, manager2, admin):
    ok = manager_c.post("/reports/schedules/new/", {**FORM, "recipients": [admin.pk, manager.pk]})
    assert ok.status_code == 302
    assert set(ReportSchedule.objects.get().recipients.all()) == {admin, manager}
    bad = manager_c.post("/reports/schedules/new/", {**FORM, "name": "X", "recipients": [manager2.pk]})
    assert bad.status_code == 200 and ReportSchedule.objects.count() == 1  # чужого менеджера выбрать нельзя


def test_admin_can_choose_any_staff(admin_c, admin, manager, client_user):
    r = admin_c.post("/reports/schedules/new/", {**FORM, "recipients": [manager.pk]})
    assert r.status_code == 302
    bad = admin_c.post("/reports/schedules/new/", {**FORM, "name": "Y", "recipients": [client_user.pk]})
    assert bad.status_code == 200  # клиента получателем сделать нельзя


def test_edit_reschedules(manager_c, manager):
    s = make_schedule(manager)
    s.reschedule()
    before = s.next_run_at
    manager_c.post(f"/reports/schedules/{s.pk}/edit/", {**FORM, "frequency": "daily", "run_hour": 3})
    s.refresh_from_db()
    assert s.frequency == "daily" and s.run_hour == 3 and s.next_run_at != before


def test_toggle_and_delete(manager_c, manager):
    s = make_schedule(manager)
    s.reschedule()
    manager_c.post(f"/reports/schedules/{s.pk}/toggle/")
    s.refresh_from_db()
    assert not s.is_active and s.next_run_at is None
    manager_c.post(f"/reports/schedules/{s.pk}/toggle/")
    s.refresh_from_db()
    assert s.is_active and s.next_run_at is not None
    assert manager_c.get(f"/reports/schedules/{s.pk}/delete/").status_code == 200
    manager_c.post(f"/reports/schedules/{s.pk}/delete/")
    assert not ReportSchedule.objects.exists()


def test_run_now_button(manager_c, manager):
    s = make_schedule(manager, send_email=False)
    r = manager_c.post(f"/reports/schedules/{s.pk}/run/", follow=True)
    assert Report.objects.count() == 1 and "Отчёт сформирован" in r.content.decode()
    s.refresh_from_db()
    assert s.last_status == "Успешно"


def test_run_now_reports_error(manager_c, manager, monkeypatch):
    monkeypatch.setattr("apps.reports.scheduling.generate_report",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("сбой генерации")))
    s = make_schedule(manager)
    r = manager_c.post(f"/reports/schedules/{s.pk}/run/", follow=True)
    assert "сбой генерации" in r.content.decode() and not Report.objects.exists()


def test_schedule_access_control(manager_c, manager2_c, admin_c, client_c, anon, manager):
    s = make_schedule(manager)
    for url in (f"/reports/schedules/{s.pk}/edit/", f"/reports/schedules/{s.pk}/delete/"):
        assert manager2_c.get(url).status_code == 404
    for action in ("toggle", "run", "delete"):
        assert manager2_c.post(f"/reports/schedules/{s.pk}/{action}/").status_code == 404
    assert manager_c.get(f"/reports/schedules/{s.pk}/toggle/").status_code == 405
    assert admin_c.get(f"/reports/schedules/{s.pk}/edit/").status_code == 200
    assert "Еженедельная" not in manager2_c.get("/reports/schedules/").content.decode()
    assert "Еженедельная" in admin_c.get("/reports/schedules/").content.decode()
    for url in ("/reports/schedules/", "/reports/schedules/new/", f"/reports/schedules/{s.pk}/edit/"):
        assert client_c.get(url).status_code == 403
        assert anon.get(url).status_code == 302
    assert client_c.post(f"/reports/schedules/{s.pk}/run/").status_code == 403


def test_schedule_changes_are_audited_and_admin_registered(manager_c, admin_c):
    manager_c.post("/reports/schedules/new/", FORM)
    assert AuditLog.objects.filter(action="create", object_type="Отчёт по расписанию").exists()
    assert admin_c.get("/admin/reports/reportschedule/").status_code == 200
    assert "Отчёты по расписанию" in manager_c.get("/reports/").content.decode()
