"""Формы входа и регистрации."""
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.clients.models import Client

from .models import User


class EmailAuthenticationForm(AuthenticationForm):
    """Форма входа по email."""

    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True}))


class ClientRegistrationForm(UserCreationForm):
    """Саморегистрация клиента (абитуриента). Роль всегда «клиент»."""

    first_name = forms.CharField(label="Имя", max_length=150)
    last_name = forms.CharField(label="Фамилия", max_length=150)
    consent = forms.BooleanField(label="Согласен на обработку персональных данных")

    class Meta:
        model = User
        fields = ("email", "first_name", "last_name")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CLIENT  # роль нельзя выбрать через форму
        if commit:
            user.save()
            # Профиль в клиентской базе создаётся автоматически
            Client.objects.create(
                full_name=f"{user.last_name} {user.first_name}",
                email=user.email,
                user=user,
                source=Client.Source.SITE,
                consent_given=True,
            )
        return user
