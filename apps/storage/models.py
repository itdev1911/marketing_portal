"""Модель защищённого файлового хранилища.

Поле file — SecureFileField (проверка MIME-типа по содержимому). Выдача файлов
идёт только через view с проверкой прав, прямого доступа к /media/ нет.
"""
import uuid

from django.conf import settings
from django.db import models

from .fields import SecureFileField


def stored_file_path(instance, filename):
    """Файл хранится под случайным именем (исходное имя — в original_name)."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"storage/{uuid.uuid4().hex}.{ext}"


class StoredFile(models.Model):
    """Файл, загруженный в хранилище отдела маркетинга."""

    title = models.CharField("Название", max_length=200)
    file = SecureFileField("Файл", upload_to=stored_file_path)
    original_name = models.CharField("Исходное имя файла", max_length=255)
    mime_type = models.CharField("MIME-тип", max_length=100, blank=True)
    size = models.PositiveBigIntegerField("Размер, байт", default=0)
    campaign = models.ForeignKey(
        "campaigns.Campaign", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="files", verbose_name="Кампания",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="uploaded_files", verbose_name="Загрузил",
    )
    created_at = models.DateTimeField("Загружен", auto_now_add=True)

    class Meta:
        verbose_name = "Файл"
        verbose_name_plural = "Файлы"
        ordering = ["-created_at"]

    def __str__(self):
        return self.title
