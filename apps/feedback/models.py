"""Модель обращений через форму обратной связи."""
from django.db import models


class Feedback(models.Model):
    """Обращение посетителя. Валидация и honeypot — в форме (шаг 5)."""

    class Status(models.TextChoices):
        NEW = "new", "Новое"
        IN_PROGRESS = "in_progress", "В обработке"
        CLOSED = "closed", "Закрыто"

    name = models.CharField("Имя", max_length=100)
    email = models.EmailField("Email")
    subject = models.CharField("Тема", max_length=200)
    message = models.TextField("Сообщение")
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField("Получено", auto_now_add=True)

    class Meta:
        verbose_name = "Обращение"
        verbose_name_plural = "Обратная связь"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} ({self.email})"
