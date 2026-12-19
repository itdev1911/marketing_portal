"""Форма клиента."""
import re

from django import forms

from apps.accounts.models import User
from apps.campaigns.access import campaigns_for

from .models import Client


class ClientForm(forms.ModelForm):
    """Форма карточки клиента. Менеджер видит только свои кампании."""

    class Meta:
        model = Client
        fields = ["full_name", "email", "phone", "city", "program", "source", "status",
                  "campaign", "manager", "notes", "consent_given"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3}),
                   "phone": forms.TextInput(attrs={"type": "tel"})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["campaign"].queryset = campaigns_for(user)
            if user.role == User.Role.MANAGER:
                del self.fields["manager"]  # назначается автоматически
            else:
                self.fields["manager"].queryset = User.objects.filter(
                    role__in=[User.Role.ADMIN, User.Role.MANAGER], is_active=True)

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if phone and not re.fullmatch(r"[+\d][\d\s()\-]{5,24}", phone):
            raise forms.ValidationError("Некорректный номер телефона.")
        return phone

    def clean(self):
        data = super().clean()
        if not data.get("email") and not data.get("phone"):
            raise forms.ValidationError("Укажите email или телефон для связи.")
        return data
