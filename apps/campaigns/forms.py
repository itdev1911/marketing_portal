"""Формы кампаний и задач (ModelForm, HTML5-валидация + clean() на сервере)."""
from django import forms

from apps.accounts.models import User

from .models import Campaign, Task

STAFF_QS = User.objects.filter(role__in=[User.Role.ADMIN, User.Role.MANAGER], is_active=True)


class CampaignForm(forms.ModelForm):
    """Форма кампании. Менеджер не выбирает ответственного — им становится он сам."""

    class Meta:
        model = Campaign
        fields = ["name", "description", "channel", "status", "budget", "spent",
                  "leads_count", "start_date", "end_date", "manager"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "budget": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "spent": forms.NumberInput(attrs={"min": 0, "step": "0.01"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["manager"].queryset = STAFF_QS
        if user is not None and user.role == User.Role.MANAGER:
            del self.fields["manager"]  # менеджер всегда ответственный за свою кампанию


class TaskForm(forms.ModelForm):
    """Форма задачи кампании."""

    class Meta:
        model = Task
        fields = ["title", "description", "assignee", "status", "priority", "due_date"]
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignee"].queryset = STAFF_QS
