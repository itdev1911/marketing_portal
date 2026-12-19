"""Модель клиентской базы (абитуриенты)."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Client(models.Model):
    """Абитуриент / потенциальный клиент вуза.

    Содержит персональные данные (152-ФЗ): доступ к записям ограничивается
    ролями на шаге 4.
    """

    class Status(models.TextChoices):
        NEW = "new", "Новый"
        CONTACTED = "contacted", "Контакт установлен"
        APPLIED = "applied", "Подал документы"
        ENROLLED = "enrolled", "Зачислен"
        REJECTED = "rejected", "Отказ"

    class Source(models.TextChoices):
        SITE = "site", "Сайт"
        SOCIAL = "social", "Социальные сети"
        EVENT = "event", "Мероприятие"
        REFERRAL = "referral", "Рекомендация"
        AD = "ad", "Реклама"
        OTHER = "other", "Другое"

    full_name = models.CharField("ФИО", max_length=200)
    email = models.EmailField("Email", blank=True)
    phone = models.CharField("Телефон", max_length=30, blank=True)
    city = models.CharField("Город", max_length=100, blank=True)
    program = models.CharField("Интересующая программа", max_length=200, blank=True)
    source = models.CharField("Источник", max_length=20, choices=Source.choices, default=Source.OTHER)
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW)
    campaign = models.ForeignKey(
        "campaigns.Campaign", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="clients", verbose_name="Кампания-источник",
    )
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="managed_clients", verbose_name="Ответственный менеджер",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="client_profile", verbose_name="Учётная запись клиента",
    )
    notes = models.TextField("Заметки", blank=True)
    consent_given = models.BooleanField("Согласие на обработку ПДн", default=False)
    created_at = models.DateTimeField("Добавлен", auto_now_add=True)
    updated_at = models.DateTimeField("Изменён", auto_now=True)

    class Meta:
        verbose_name = "Клиент"
        verbose_name_plural = "Клиенты"
        ordering = ["-created_at"]

    def __str__(self):
        return self.full_name

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("clients:detail", args=[self.pk])


class ClientStatusChange(models.Model):
    """Запись истории: клиент перешёл из одного статуса в другой.

    Создаётся автоматически (apps/clients/signals.py) при добавлении клиента и при
    каждой смене статуса. На ней строится воронка конверсии (сроки и проценты переходов).
    """

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="status_changes",
                               verbose_name="Клиент")
    from_status = models.CharField("Прежний статус", max_length=20, blank=True, choices=Client.Status.choices)
    to_status = models.CharField("Новый статус", max_length=20, choices=Client.Status.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="client_status_changes", verbose_name="Кто изменил")
    changed_at = models.DateTimeField("Когда", default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "Смена статуса клиента"
        verbose_name_plural = "История статусов клиентов"
        ordering = ["changed_at", "id"]

    def __str__(self):
        return f"{self.client}: {self.from_status or '—'} → {self.to_status}"
