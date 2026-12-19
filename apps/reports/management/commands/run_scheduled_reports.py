"""Запуск отчётов по расписанию. Вызывается по таймеру (раз в час) или вручную.

    python manage.py run_scheduled_reports

Выполняет все включённые расписания, у которых наступило время следующего запуска.
Пример для cron (каждый час):   0 * * * * /path/to/venv/bin/python /path/to/manage.py run_scheduled_reports
"""
from django.core.management.base import BaseCommand

from apps.reports.scheduling import run_due_schedules


class Command(BaseCommand):
    help = "Формирует и рассылает отчёты по расписанию, срок которых наступил"

    def handle(self, *args, **options):
        results = run_due_schedules()
        if not results:
            self.stdout.write("Нет расписаний к запуску")
        for schedule, report in results:
            if report:
                self.stdout.write(self.style.SUCCESS(f"{schedule.name}: {report.title} — {schedule.last_status}"))
            else:
                self.stdout.write(self.style.ERROR(f"{schedule.name}: {schedule.last_status}"))
