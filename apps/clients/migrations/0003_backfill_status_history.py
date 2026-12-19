"""Перенос существующих клиентов в историю статусов.

Для клиентов, добавленных до появления истории, создаётся одна запись:
«появился в текущем статусе» на момент добавления клиента.
"""
from django.db import migrations


def backfill(apps, schema_editor):
    Client = apps.get_model("clients", "Client")
    Change = apps.get_model("clients", "ClientStatusChange")
    existing = set(Change.objects.values_list("client_id", flat=True))
    Change.objects.bulk_create([
        Change(client_id=c.pk, from_status="", to_status=c.status, changed_at=c.created_at)
        for c in Client.objects.exclude(pk__in=existing)
    ])


class Migration(migrations.Migration):

    dependencies = [("clients", "0002_clientstatuschange")]

    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
