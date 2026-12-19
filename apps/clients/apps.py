"""Конфигурация приложения «Клиентская база»."""
from django.apps import AppConfig


class ClientsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.clients"
    verbose_name = "Клиентская база"

    def ready(self):
        from . import signals
        signals.connect()
