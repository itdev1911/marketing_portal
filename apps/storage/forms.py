"""Форма загрузки файла."""
from django import forms

from apps.campaigns.access import campaigns_for

from .models import StoredFile


class UploadForm(forms.ModelForm):
    """Загрузка файла; проверка типа выполняет SecureFileField."""

    class Meta:
        model = StoredFile
        fields = ["title", "campaign", "file"]

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Прикрепить файл можно только к доступной пользователю кампании
        self.fields["campaign"].queryset = campaigns_for(user)
        self.fields["campaign"].required = False
