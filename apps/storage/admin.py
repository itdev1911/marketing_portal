"""Админ-панель файлового хранилища."""
from django.contrib import admin

from .models import StoredFile


@admin.register(StoredFile)
class StoredFileAdmin(admin.ModelAdmin):
    list_display = ("title", "original_name", "mime_type", "size", "uploaded_by", "created_at")
    search_fields = ("title", "original_name")
