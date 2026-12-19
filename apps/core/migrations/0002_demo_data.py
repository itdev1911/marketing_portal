"""Демонстрационные данные: после первого `migrate` в базе уже есть пользователи, кампании, клиенты и т.д.

БЕЗОПАСНОСТЬ. Миграция создаёт учётные записи с известными паролями (admin123, manager123, client123),
поэтому загрузка включена только в разработке:
  - LOAD_DEMO_DATA=True  в .env — загрузить всегда;
  - LOAD_DEMO_DATA=False в .env — не загружать никогда;
  - не задано             — загружать только при DEBUG=True (config.settings.development).
На сервере (production, DEBUG=False) данные по умолчанию НЕ создаются.
Если в базе уже есть кампании, миграция ничего не добавляет. Откат миграции удаляет только демо-записи.
"""
import os

from django.conf import settings
from django.db import migrations


def demo_data_enabled():
    flag = os.getenv("LOAD_DEMO_DATA", "").strip().lower()
    if flag:
        return flag in ("1", "true", "yes", "on")
    return bool(settings.DEBUG)


def load(state_apps, schema_editor):
    if not demo_data_enabled():
        return
    from apps.core.demo_data import load_demo_data
    load_demo_data(state_apps, only_if_empty=True)


def unload(state_apps, schema_editor):
    from apps.core.demo_data import remove_demo_data
    remove_demo_data(state_apps)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
        ("campaigns", "0001_initial"),
        ("clients", "0003_backfill_status_history"),
        ("feedback", "0001_initial"),
        ("notifications", "0001_initial"),
        ("reports", "0002_reportschedule"),
        ("core", "0001_initial"),
    ]

    operations = [migrations.RunPython(load, unload)]
