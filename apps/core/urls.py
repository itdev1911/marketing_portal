"""Маршруты главной страницы и аналитики."""
from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.home, name="home"),
    path("analytics/", views.analytics_view, name="analytics"),
    path("analytics/funnel/", views.funnel_view, name="funnel"),
]
