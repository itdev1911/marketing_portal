"""Планировщик отчётов: расчёт времени запуска, период отчёта и выполнение расписания."""
import logging
from datetime import timedelta

from django.core.mail import EmailMessage
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log as audit_log
from apps.notifications.models import Notification
from apps.notifications.services import notify

from .generators import generate_report
from .models import Report, ReportSchedule

logger = logging.getLogger(__name__)


def compute_next_run(schedule, after=None):
    """Ближайший запуск строго после момента after (по местному времени)."""
    now = timezone.localtime(after or timezone.now())
    base = now.replace(hour=schedule.run_hour, minute=0, second=0, microsecond=0)
    freq = schedule.frequency
    if freq == ReportSchedule.Frequency.DAILY:
        candidate = base if base > now else base + timedelta(days=1)
    elif freq == ReportSchedule.Frequency.WEEKLY:
        candidate = base + timedelta(days=(schedule.weekday - base.weekday()) % 7)
        if candidate <= now:
            candidate += timedelta(days=7)
    else:  # ежемесячно; день 1–28 существует в любом месяце
        candidate = base.replace(day=schedule.day_of_month)
        if candidate <= now:
            year, month = (candidate.year + 1, 1) if candidate.month == 12 else (candidate.year, candidate.month + 1)
            candidate = candidate.replace(year=year, month=month)
    return candidate


def report_period(frequency, today):
    """Период данных отчёта: ежедневно — вчера, еженедельно — последние 7 дней, ежемесячно — прошлый месяц."""
    if frequency == ReportSchedule.Frequency.DAILY:
        day = today - timedelta(days=1)
        return day, day
    if frequency == ReportSchedule.Frequency.WEEKLY:
        return today - timedelta(days=7), today - timedelta(days=1)
    last_of_prev = today.replace(day=1) - timedelta(days=1)
    return last_of_prev.replace(day=1), last_of_prev


def recipients_of(schedule):
    """Активные получатели; если не выбраны — владелец."""
    people = list(schedule.recipients.filter(is_active=True))
    return people or [schedule.owner]


def run_schedule(schedule, now=None):
    """Формирует отчёт по расписанию, сохраняет его, уведомляет и отправляет получателям.

    Возвращает Report или None при ошибке. Ошибка не прерывает работу других расписаний;
    следующий запуск в любом случае переносится вперёд, чтобы не повторять сбой каждый час.
    """
    now = now or timezone.now()
    report = None
    try:
        owner = schedule.owner
        if not owner.is_active or owner.role == User.Role.CLIENT:
            raise PermissionError("владелец расписания неактивен или не является сотрудником")
        start, end = report_period(schedule.frequency, timezone.localtime(now).date())
        report = generate_report(schedule.kind, schedule.file_format, owner, start, end)
        report.title = f"{schedule.name}: {start:%d.%m.%Y} — {end:%d.%m.%Y}"
        report.save(update_fields=["title"])
        audit_log(None, AuditLog.Action.REPORT, report, user=owner)  # запуск вне запроса — пишем явно
        status = "Успешно"
        people = recipients_of(schedule)
        for person in people:
            notify(person, Notification.Type.REPORT, f"Сформирован отчёт по расписанию «{report.title}»")
        if schedule.send_email:
            emails = [p.email for p in people if p.email]
            try:
                message = EmailMessage(
                    subject=f"Отчёт: {report.title}",
                    body=f"Во вложении отчёт по расписанию «{schedule.name}».\nПериод: {start:%d.%m.%Y} — {end:%d.%m.%Y}.",
                    to=emails)
                with report.file.open("rb") as fh:
                    message.attach(report.file.name.rsplit("/", 1)[-1], fh.read())
                message.send(fail_silently=False)
            except Exception as exc:  # noqa: BLE001 — сбой почты не отменяет сформированный отчёт
                logger.exception("Не удалось отправить отчёт по расписанию %s", schedule.pk)
                status = f"Отчёт сформирован, письмо не отправлено: {exc}"
    except Exception as exc:  # noqa: BLE001
        logger.exception("Ошибка расписания %s", schedule.pk)
        status = f"Ошибка: {exc}"
        report = None
    schedule.last_run_at = now
    schedule.last_status = status[:300]
    schedule.next_run_at = compute_next_run(schedule, now) if schedule.is_active else None
    schedule.save(update_fields=["last_run_at", "last_status", "next_run_at"])
    return report


def run_due_schedules(now=None):
    """Запускает все включённые расписания, срок которых наступил. Возвращает список (расписание, отчёт)."""
    now = now or timezone.now()
    due = ReportSchedule.objects.filter(is_active=True, next_run_at__lte=now).select_related("owner")
    return [(s, run_schedule(s, now)) for s in due]
