"""SecureFileField — поле файла с проверкой типа по СОДЕРЖИМОМУ, а не по расширению.

Определение MIME-типа выполняется по сигнатурам (magic bytes) на чистом Python,
без внешних библиотек (libmagic), поэтому работает одинаково в Windows и Linux.
Файл принимается, только если:
  1. расширение входит в белый список;
  2. размер не превышает MAX_UPLOAD_SIZE;
  3. фактический тип по содержимому соответствует расширению
     (переименованный .exe -> .pdf отклоняется).
"""
import os
import zipfile

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

OLE = "application/x-ole-storage"  # старые форматы Office (.doc, .xls)
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

# Белый список: расширение -> допустимые результаты определения по содержимому
ALLOWED_EXTENSIONS = {
    "pdf": {"application/pdf"},
    "png": {"image/png"},
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
    "gif": {"image/gif"},
    "docx": {DOCX},
    "xlsx": {XLSX},
    "pptx": {PPTX},
    "doc": {OLE},
    "xls": {OLE},
    "txt": {"text/plain"},
    "csv": {"text/plain"},
}

# MIME-тип, под которым файл отдаётся пользователю
FINAL_MIME = {"doc": "application/msword", "xls": "application/vnd.ms-excel", "csv": "text/csv"}


def get_extension(filename):
    return os.path.splitext(filename or "")[1].lstrip(".").lower()


def detect_mime(file):
    """Определяет MIME-тип по содержимому файла. Позиция чтения возвращается в начало."""
    file.seek(0)
    head = file.read(8192)
    file.seek(0)
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return OLE
    if head.startswith(b"PK\x03\x04"):
        try:
            names = zipfile.ZipFile(file).namelist()
        except zipfile.BadZipFile:
            return "application/octet-stream"
        finally:
            file.seek(0)
        if "[Content_Types].xml" in names:
            if any(n.startswith("word/") for n in names):
                return DOCX
            if any(n.startswith("xl/") for n in names):
                return XLSX
            if any(n.startswith("ppt/") for n in names):
                return PPTX
        return "application/zip"
    if head.startswith(b"MZ") or head.startswith(b"\x7fELF"):
        return "application/x-executable"
    if head and b"\x00" not in head:
        control = sum(1 for b in head if b < 9 or 13 < b < 32)
        if control / len(head) < 0.01:
            return "text/plain"
    return "application/octet-stream"


def resolve_mime(detected, filename):
    """MIME-тип для хранения и выдачи (учитывает .doc/.xls/.csv)."""
    return FINAL_MIME.get(get_extension(filename), detected)


class SecureFileValidator:
    """Проверяет расширение, размер и соответствие содержимого расширению."""

    def __call__(self, value):
        if getattr(value, "_committed", False):
            return  # уже сохранённый файл повторно не проверяем
        ext = get_extension(value.name)
        if ext not in ALLOWED_EXTENSIONS:
            raise ValidationError(
                "Недопустимый тип файла. Разрешены: " + ", ".join(sorted(ALLOWED_EXTENSIONS)) + ".",
                code="bad_extension")
        if value.size > settings.MAX_UPLOAD_SIZE:
            raise ValidationError(
                f"Файл слишком большой (максимум {settings.MAX_UPLOAD_SIZE // (1024 * 1024)} МБ).",
                code="too_large")
        if value.size == 0:
            raise ValidationError("Файл пустой.", code="empty")
        detected = detect_mime(value.file)
        if detected not in ALLOWED_EXTENSIONS[ext]:
            raise ValidationError(
                "Содержимое файла не соответствует его расширению или тип файла запрещён.",
                code="mime_mismatch")

    def __eq__(self, other):
        return isinstance(other, SecureFileValidator)

    def deconstruct(self):
        return ("apps.storage.fields.SecureFileValidator", [], {})


class SecureFileField(models.FileField):
    """FileField со встроенной проверкой типа и размера (см. SecureFileValidator)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.validators = [*self.validators, SecureFileValidator()]

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs.pop("validators", None)  # валидатор добавляется в __init__
        return name, path, args, kwargs
