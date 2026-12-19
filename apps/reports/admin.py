"""Админ-панель отчётов и расписаний."""
from django.contrib import admin

from .models import Report, ReportSchedule


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "file_format", "created_by", "created_at")
    list_filter = ("kind", "file_format")


@admin.register(ReportSchedule)
class ReportScheduleAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "file_format", "frequency", "owner", "is_active", "next_run_at", "last_run_at")
    list_filter = ("frequency", "is_active", "kind")
    search_fields = ("name", "owner__email")
    readonly_fields = ("next_run_at", "last_run_at", "last_status")
    filter_horizontal = ("recipients",)
