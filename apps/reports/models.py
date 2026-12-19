"""Модель сформированных отчётов (.docx / .xlsx)."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def report_upload_path(instance, filename):
    """Путь хранения отчёта: reports/ГГГГ/ММ/имя."""
    from django.utils import timezone
    now = timezone.now()
    return f"reports/{now:%Y/%m}/{filename}"


class Report(models.Model):
    """Отчёт, автоматически сформированный порталом."""

    class Kind(models.TextChoices):
        CAMPAIGNS = "campaigns", "Реестр рекламных кампаний"
        CLIENTS = "clients", "Клиентская база"
        EFFICIENCY = "efficiency", "Эффективность кампаний"

    class Format(models.TextChoices):
        DOCX = "docx", "Word (.docx)"
        XLSX = "xlsx", "Excel (.xlsx)"

    title = models.CharField("Название", max_length=200)
    kind = models.CharField("Тип отчёта", max_length=20, choices=Kind.choices)
    file_format = models.CharField("Формат", max_length=5, choices=Format.choices)
    period_start = models.DateField("Начало периода", null=True, blank=True)
    period_end = models.DateField("Конец периода", null=True, blank=True)
    file = models.FileField("Файл", upload_to=report_upload_path)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="reports", verbose_name="Автор",
    )
    created_at = models.DateTimeField("Сформирован", auto_now_add=True)

    class Meta:
        verbose_name = "Отчёт"
        verbose_name_plural = "Отчёты"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class ReportSchedule(models.Model):
    """Шаблон отчёта по расписанию: отчёт формируется автоматически и рассылается получателям.

    Данные отчёта строятся от имени владельца (менеджер получает отчёт только по своим данным).
    Запуск выполняет команда run_scheduled_reports (по таймеру или cron).
    """

    class Frequency(models.TextChoices):
        DAILY = "daily", "Ежедневно"
        WEEKLY = "weekly", "Еженедельно"
        MONTHLY = "monthly", "Ежемесячно"

    WEEKDAYS = [(0, "понедельник"), (1, "вторник"), (2, "среда"), (3, "четверг"),
                (4, "пятница"), (5, "суббота"), (6, "воскресенье")]

    name = models.CharField("Название", max_length=150)
    kind = models.CharField("Тип отчёта", max_length=20, choices=Report.Kind.choices)
    file_format = models.CharField("Формат", max_length=5, choices=Report.Format.choices, default=Report.Format.XLSX)
    frequency = models.CharField("Периодичность", max_length=10, choices=Frequency.choices,
                                 default=Frequency.WEEKLY)
    weekday = models.PositiveSmallIntegerField("День недели (для еженедельных)", choices=WEEKDAYS, default=0)
    day_of_month = models.PositiveSmallIntegerField(
        "День месяца (для ежемесячных, 1–28)", default=1,
        validators=[MinValueValidator(1), MaxValueValidator(28)])
    run_hour = models.PositiveSmallIntegerField(
        "Час запуска (0–23)", default=8, validators=[MinValueValidator(0), MaxValueValidator(23)])
    recipients = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="report_subscriptions",
                                        verbose_name="Получатели (если не выбраны — владелец)")
    send_email = models.BooleanField("Отправлять файл на email", default=True)
    is_active = models.BooleanField("Включено", default=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="report_schedules",
                              verbose_name="Владелец")
    next_run_at = models.DateTimeField("Следующий запуск", null=True, blank=True, db_index=True)
    last_run_at = models.DateTimeField("Последний запуск", null=True, blank=True)
    last_status = models.CharField("Результат последнего запуска", max_length=300, blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Отчёт по расписанию"
        verbose_name_plural = "Отчёты по расписанию"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def schedule_text(self):
        """Человекочитаемое расписание: «Еженедельно, понедельник, 08:00»."""
        when = f"{self.run_hour:02d}:00"
        if self.frequency == self.Frequency.WEEKLY:
            return f"Еженедельно, {dict(self.WEEKDAYS)[self.weekday]}, {when}"
        if self.frequency == self.Frequency.MONTHLY:
            return f"Ежемесячно, {self.day_of_month}-го числа, {when}"
        return f"Ежедневно, {when}"

    def reschedule(self, after=None, save=True):
        """Пересчитывает время следующего запуска."""
        from .scheduling import compute_next_run
        self.next_run_at = compute_next_run(self, after) if self.is_active else None
        if save:
            self.save(update_fields=["next_run_at"])
