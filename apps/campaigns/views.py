"""CRUD рекламных кампаний и задач с разграничением доступа по ролям."""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from apps.accounts.models import User
from apps.accounts.permissions import STAFF_ROLES, RoleRequiredMixin, can_see_budget, role_required
from apps.notifications.models import Notification
from apps.notifications.services import notify

from .access import campaigns_for, tasks_for
from .forms import CampaignForm, TaskForm
from .models import Campaign, Task


class BudgetContextMixin:
    """Передаёт в шаблон флаг: показывать ли финансовые данные."""

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["show_budget"] = can_see_budget(self.request.user)
        return ctx


class CampaignListView(LoginRequiredMixin, BudgetContextMixin, ListView):
    """Реестр кампаний: поиск по названию, фильтр по статусу, пагинация."""

    template_name = "campaigns/list.html"
    paginate_by = 10

    def get_queryset(self):
        qs = campaigns_for(self.request.user).select_related("manager")
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "")
        if q:
            qs = qs.filter(name__icontains=q)
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(q=self.request.GET.get("q", ""), status=self.request.GET.get("status", ""),
                   statuses=Campaign.Status.choices)
        return ctx


class CampaignDetailView(LoginRequiredMixin, BudgetContextMixin, DetailView):
    template_name = "campaigns/detail.html"

    def get_queryset(self):
        return campaigns_for(self.request.user)  # чужая кампания -> 404

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if self.request.user.role != User.Role.CLIENT:
            ctx["tasks"] = self.object.tasks.select_related("assignee")
        return ctx


class CampaignFormMixin(RoleRequiredMixin, SuccessMessageMixin):
    allowed_roles = STAFF_ROLES
    model = Campaign
    form_class = CampaignForm
    template_name = "form.html"

    def get_queryset(self):
        return campaigns_for(self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs


class CampaignCreateView(CampaignFormMixin, CreateView):
    success_message = "Кампания создана"

    def form_valid(self, form):
        if self.request.user.role == User.Role.MANAGER:
            form.instance.manager = self.request.user
        response = super().form_valid(form)
        c = self.object
        # Уведомления: ответственному и администраторам (кроме автора действия)
        recipients = {c.manager} | set(User.objects.filter(role=User.Role.ADMIN))
        for u in recipients:
            if u != self.request.user:
                notify(u, Notification.Type.CAMPAIGN, f"Создана кампания «{c.name}»")
        return response

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title="Новая кампания", cancel_url=reverse("campaigns:list"))
        return ctx


class CampaignUpdateView(CampaignFormMixin, UpdateView):
    success_message = "Кампания сохранена"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title=f"Редактирование: {self.object.name}", cancel_url=self.object.get_absolute_url())
        return ctx


class CampaignDeleteView(RoleRequiredMixin, DeleteView):
    allowed_roles = STAFF_ROLES
    template_name = "confirm_delete.html"
    success_url = reverse_lazy("campaigns:list")

    def get_queryset(self):
        return campaigns_for(self.request.user)

    def form_valid(self, form):
        messages.success(self.request, "Кампания удалена")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title="Удаление кампании", cancel_url=self.object.get_absolute_url())
        return ctx


# ---------- Задачи ----------

class TaskCreateView(RoleRequiredMixin, SuccessMessageMixin, CreateView):
    allowed_roles = STAFF_ROLES
    form_class = TaskForm
    template_name = "form.html"
    success_message = "Задача добавлена"

    def dispatch(self, request, *args, **kwargs):
        self.campaign = None
        if request.user.is_authenticated:
            self.campaign = get_object_or_404(campaigns_for(request.user), pk=kwargs["campaign_pk"])
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.campaign = self.campaign
        response = super().form_valid(form)
        t = self.object
        if t.assignee and t.assignee != self.request.user:
            notify(t.assignee, Notification.Type.TASK, f"Вам назначена задача «{t.title}» ({self.campaign.name})")
        return response

    def get_success_url(self):
        return self.campaign.get_absolute_url()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title=f"Новая задача: {self.campaign.name}", cancel_url=self.campaign.get_absolute_url())
        return ctx


class TaskAccessMixin(RoleRequiredMixin):
    allowed_roles = STAFF_ROLES

    def get_queryset(self):
        return tasks_for(self.request.user)

    def get_success_url(self):
        return self.object.campaign.get_absolute_url()


class TaskUpdateView(TaskAccessMixin, SuccessMessageMixin, UpdateView):
    form_class = TaskForm
    template_name = "form.html"
    success_message = "Задача сохранена"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title=f"Задача: {self.object.title}", cancel_url=self.object.campaign.get_absolute_url())
        return ctx


class TaskDeleteView(TaskAccessMixin, DeleteView):
    template_name = "confirm_delete.html"

    def form_valid(self, form):
        messages.success(self.request, "Задача удалена")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title="Удаление задачи", cancel_url=self.object.campaign.get_absolute_url())
        return ctx


# ---------- Канбан-доска задач ----------

class TaskBoardView(RoleRequiredMixin, TemplateView):
    """Доска задач: три колонки по статусам, перенос карточек мышью (static/js/board.js).

    Видны только задачи доступных пользователю кампаний (менеджер — по своим).
    Фильтры: ?campaign=<id> и ?mine=1 (только назначенные мне).
    """

    allowed_roles = STAFF_ROLES
    template_name = "campaigns/board.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user, get = self.request.user, self.request.GET
        tasks = tasks_for(user)
        campaign_id = get.get("campaign", "")
        if campaign_id.isdigit():
            tasks = tasks.filter(campaign_id=int(campaign_id))
        mine = get.get("mine") == "1"
        if mine:
            tasks = tasks.filter(assignee=user)
        tasks = list(tasks.order_by("due_date", "-id"))
        ctx["columns"] = [
            {"status": value, "label": label, "tasks": [t for t in tasks if t.status == value]}
            for value, label in Task.Status.choices
        ]
        ctx.update(campaigns=campaigns_for(user), campaign_id=campaign_id, mine=mine,
                   statuses=Task.Status.choices)
        return ctx


@role_required(*STAFF_ROLES)
@require_POST
def task_move(request, pk):
    """Смена статуса задачи при переносе карточки (AJAX). Чужая задача -> 404."""
    task = get_object_or_404(tasks_for(request.user), pk=pk)
    status = request.POST.get("status", "")
    if status not in Task.Status.values:
        return JsonResponse({"ok": False, "error": "Недопустимый статус"}, status=400)
    task.status = status
    task.save(update_fields=["status"])
    return JsonResponse({"ok": True, "status": status, "label": task.get_status_display()})
