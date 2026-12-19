"""Форма обратной связи: HTML5-валидация, clean() и honeypot-защита от спама."""
from django import forms

from .models import Feedback


class FeedbackForm(forms.ModelForm):
    """Обращение посетителя. Поле website скрыто от людей: бот его заполнит."""

    website = forms.CharField(required=False, label="Сайт",
                              widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = Feedback
        fields = ["name", "email", "subject", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5, "minlength": 10, "maxlength": 3000})}

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if len(message) < 10:
            raise forms.ValidationError("Сообщение слишком короткое (минимум 10 символов).")
        if len(message) > 3000:
            raise forms.ValidationError("Сообщение слишком длинное (максимум 3000 символов).")
        return message

    def clean(self):
        data = super().clean()
        if "http://" in (data.get("message") or "").lower() and (data.get("message") or "").lower().count("http") > 3:
            raise forms.ValidationError("Слишком много ссылок в сообщении.")
        return data

    @property
    def is_spam(self):
        """True, если скрытое поле заполнено (так делают боты)."""
        return bool(self.cleaned_data.get("website"))
