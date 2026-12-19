"""Представления: вход, выход, регистрация клиента, профиль."""
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from .forms import ClientRegistrationForm, EmailAuthenticationForm


class PortalLoginView(LoginView):
    """Вход в портал по email и паролю."""

    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True


class PortalLogoutView(LogoutView):
    """Выход (только POST) с возвратом на страницу входа."""

    next_page = reverse_lazy("accounts:login")
    http_method_names = ["post", "options"]  # GET-выход запрещён (защита от принудительного выхода по ссылке)


def register(request):
    """Регистрация нового клиента; после неё пользователь сразу входит."""
    if request.user.is_authenticated:
        return redirect("core:home")
    form = ClientRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("core:home")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    """Личный кабинет: данные пользователя и его роль."""
    return render(request, "accounts/profile.html")
