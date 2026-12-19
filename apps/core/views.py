"""Главная страница, дашборды и аналитика."""
from django.shortcuts import render

from apps.accounts.permissions import STAFF_ROLES, role_required
from apps.clients.funnel import build_funnel

from . import analytics as stats
from .forms import ChannelFilterForm, FunnelFilterForm


def home(request):
    """Главная: гость видит описание портала, сотрудник и клиент — свой дашборд."""
    user = request.user
    if not user.is_authenticated:
        return render(request, "core/home.html")
    if user.role in STAFF_ROLES:
        return render(request, "core/dashboard_staff.html", {"d": stats.staff_dashboard(user)})
    return render(request, "core/dashboard_client.html", {"d": stats.client_dashboard(user)})


@role_required(*STAFF_ROLES)
def analytics_view(request):
    """Страница аналитики: сравнение каналов за выбранный период, топ кампаний, динамика клиентов."""
    form = ChannelFilterForm(request.GET or None)
    data = form.cleaned_data if form.is_bound and form.is_valid() else {}  # неверный фильтр -> без фильтра
    channels = stats.channel_comparison(request.user, data.get("date_from"), data.get("date_to"),
                                        bool(data.get("compare")))
    return render(request, "core/analytics.html",
                  {"a": stats.analytics(request.user), "form": form, "ch": channels})


@role_required(*STAFF_ROLES)
def funnel_view(request):
    """Воронка конверсии клиентов: проценты переходов между этапами и сроки."""
    form = FunnelFilterForm(request.GET or None, user=request.user)
    data = form.cleaned_data if form.is_bound and form.is_valid() else {}
    funnel = build_funnel(request.user, data.get("date_from"), data.get("date_to"), data.get("campaign"))
    return render(request, "core/funnel.html", {"form": form, "f": funnel})
