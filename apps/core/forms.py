"""Формы фильтров аналитики (период, сравнение, кампания)."""
from django import forms

from apps.campaigns.access import campaigns_for


class PeriodForm(forms.Form):
    """Выбор периода по датам (обе даты необязательны)."""

    date_from = forms.DateField(label="С", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(label="По", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        data = super().clean()
        start, end = data.get("date_from"), data.get("date_to")
        if start and end and end < start:
            raise forms.ValidationError("Конец периода раньше его начала.")
        return data


class ChannelFilterForm(PeriodForm):
    """Сравнение каналов: период и сравнение с предыдущим периодом такой же длины."""

    compare = forms.BooleanField(label="Сравнить с предыдущим периодом", required=False)

    def clean(self):
        data = super().clean()
        if data.get("compare") and not (data.get("date_from") and data.get("date_to")):
            raise forms.ValidationError("Для сравнения укажите обе даты периода.")
        return data


class FunnelFilterForm(PeriodForm):
    """Воронка: период добавления клиентов и необязательная кампания-источник."""

    campaign = forms.ModelChoiceField(label="Кампания", required=False, queryset=None,
                                      empty_label="Все кампании")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["campaign"].queryset = campaigns_for(user)
