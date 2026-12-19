"""Модели реестра рекламных кампаний и задач по ним."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Campaign(models.Model):
    """Рекламная кампания отдела маркетинга (запись единого реестра)."""

    class Channel(models.TextChoices):
        SOCIAL = "social", "Социальные сети"
        CONTEXT = "context", "Контекстная реклама"
        EMAIL = "email", "Email-рассылка"
        EVENT = "event", "Мероприятие / день открытых дверей"
        SEO = "seo", "SEO / сайт"
        OFFLINE = "offline", "Наружная и печатная реклама"
        OTHER = "other", "Другое"

    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        PLANNED = "planned", "Запланирована"
        ACTIVE = "active", "Идёт"
        PAUSED = "paused", "Приостановлена"
        COMPLETED = "completed", "Завершена"
        CANCELLED = "cancelled", "Отменена"

    name = models.CharField("Название", max_length=200)
    description = models.TextField("Описание", blank=True)
    channel = models.CharField("Канал", max_length=20, choices=Channel.choices, default=Channel.OTHER)
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.DRAFT)
    budget = models.DecimalField("Бюджет, ₽", max_digits=12, decimal_places=2, default=0)
    spent = models.DecimalField("Израсходовано, ₽", max_digits=12, decimal_places=2, default=0)
    start_date = models.DateField("Дата начала")
    end_date = models.DateField("Дата окончания")
    leads_count = models.PositiveIntegerField("Привлечено обращений", default=0)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="campaigns",
        verbose_name="Ответственный менеджер",
    )
    created_at = models.DateTimeField("Создана", auto_now_add=True)
    updated_at = models.DateTimeField("Изменена", auto_now=True)

    class Meta:
        verbose_name = "Рекламная кампания"
        verbose_name_plural = "Рекламные кампании"
        ordering = ["-start_date", "-id"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("campaigns:detail", args=[self.pk])

    def clean(self):
        """Серверная валидация: даты и расходы."""
        errors = {}
        if self.start_date and self.end_date and self.end_date < self.start_date:
            errors["end_date"] = "Дата окончания раньше даты начала."
        if self.spent is not None and self.budget is not None and self.spent > self.budget:
            errors["spent"] = "Расходы превышают бюджет."
        if errors:  # показываем все ошибки сразу
            raise ValidationError(errors)

    @property
    def cost_per_lead(self):
        """Стоимость одного обращения (None, если обращений нет)."""
        if not self.leads_count:
            return None
        return self.spent / self.leads_count


class Task(models.Model):
    """Задача в рамках рекламной кампании."""

    class Status(models.TextChoices):
        TODO = "todo", "К выполнению"
        IN_PROGRESS = "in_progress", "В работе"
        DONE = "done", "Выполнена"

    class Priority(models.TextChoices):
        LOW = "low", "Низкий"
        MEDIUM = "medium", "Средний"
        HIGH = "high", "Высокий"

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="tasks", verbose_name="Кампания")
    title = models.CharField("Название", max_length=200)
    description = models.TextField("Описание", blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_tasks", verbose_name="Исполнитель",
    )
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.TODO)
    priority = models.CharField("Приоритет", max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    due_date = models.DateField("Срок", null=True, blank=True)
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"
        ordering = ["due_date", "-id"]

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        """Задача просрочена: срок прошёл, а она не выполнена."""
        from django.utils import timezone
        return bool(self.due_date and self.status != self.Status.DONE and self.due_date < timezone.localdate())
