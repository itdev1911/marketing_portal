"""Ежедневное резервное копирование БД.

Запуск вручную:  python manage.py backup_db [--keep 14]
По расписанию (cron, ежедневно в 03:00):
    0 3 * * * /path/to/venv/bin/python /path/to/manage.py backup_db
"""
from django.core.management.base import BaseCommand, CommandError

from apps.core.backup import BackupError, create_backup


class Command(BaseCommand):
    help = "Создаёт резервную копию БД и удаляет старые копии"

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=None, help="Сколько последних копий хранить")

    def handle(self, *args, **options):
        try:
            path = create_backup(keep=options["keep"])
        except BackupError as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(f"Резервная копия создана: {path}"))
