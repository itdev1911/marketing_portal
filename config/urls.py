"""Корневая маршрутизация проекта."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("campaigns/", include("apps.campaigns.urls")),
    path("clients/", include("apps.clients.urls")),
    path("reports/", include("apps.reports.urls")),
    path("files/", include("apps.storage.urls")),
    path("feedback/", include("apps.feedback.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("", include("apps.core.urls")),
]
