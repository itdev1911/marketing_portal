"""Админ-панель клиентской базы."""
from django.contrib import admin

from .models import Client


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "phone", "status", "source", "manager", "created_at")
    list_filter = ("status", "source")
    search_fields = ("full_name", "email", "phone")
