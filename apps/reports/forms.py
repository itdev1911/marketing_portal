"""Форма параметров отчёта."""
from django import forms
from django.db.models import Q

from apps.accounts.models import User

from .models import Report, ReportSchedule


class ReportForm(forms.Form):
    """Выбор типа, формата и периода отчёта."""

    kind = forms.ChoiceField(label="Тип отчёта", choices=Report.Kind.choices)
    file_format = forms.ChoiceField(label="Формат", choices=Report.Format.choices)
    period_start = forms.DateField(label="Начало периода", required=False,
                                   widget=forms.DateInput(attrs={"type": "date"}))
    period_end = forms.DateField(label="Конец периода", required=False,
                                 widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        data = super().clean()
        start, end = data.get("period_start"), data.get("period_end")
        if start and end and end < start:
            raise forms.ValidationError("Конец периода раньше его начала.")
        return data


class ReportScheduleForm(forms.ModelForm):
    """Создание и правка шаблона отчёта по расписанию.

    Получателей выбирают из сотрудников: менеджер может выбрать себя и администраторов
    (чужому менеджеру его данные отправить нельзя), администратор — любых сотрудников.
    """

    class Meta:
        model = ReportSchedule
        fields = ["name", "kind", "file_format", "frequency", "weekday", "day_of_month", "run_hour",
                  "recipients", "send_email", "is_active"]
        widgets = {"recipients": forms.CheckboxSelectMultiple}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        staff = User.objects.filter(is_active=True, role__in=[User.Role.ADMIN, User.Role.MANAGER])
        if user.role == User.Role.MANAGER:
            staff = staff.filter(Q(role=User.Role.ADMIN) | Q(pk=user.pk))
        self.fields["recipients"].queryset = staff.order_by("email")
        self.fields["recipients"].label_from_instance = lambda u: f"{u.email} ({u.get_role_display()})"
