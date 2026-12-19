"""Админ-панель кампаний и задач."""
from django.contrib import admin

from .models import Campaign, Task


class TaskInline(admin.TabularInline):
    model = Task
    extra = 0


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "channel", "status", "budget", "spent", "start_date", "end_date", "manager")
    list_filter = ("status", "channel")
    search_fields = ("name",)
    inlines = [TaskInline]


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "campaign", "assignee", "status", "priority", "due_date")
    list_filter = ("status", "priority")
    search_fields = ("title",)
