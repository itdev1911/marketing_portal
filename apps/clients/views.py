"""CRUD клиентской базы (только сотрудники, с ограничением по ролям)."""
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Q
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from apps.accounts.models import User
from apps.accounts.permissions import STAFF_ROLES, RoleRequiredMixin

from .access import clients_for
from .forms import ClientForm
from .models import Client


class ClientBase(RoleRequiredMixin):
    allowed_roles = STAFF_ROLES
    model = Client

    def get_queryset(self):
        return clients_for(self.request.user).select_related("campaign", "manager")


class ClientListView(ClientBase, ListView):
    """Список клиентов: поиск по ФИО/email/телефону, фильтр по статусу."""

    template_name = "clients/list.html"
    paginate_by = 10

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "")
        if q:
            qs = qs.filter(Q(full_name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q))
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(q=self.request.GET.get("q", ""), status=self.request.GET.get("status", ""),
                   statuses=Client.Status.choices)
        return ctx


class ClientDetailView(ClientBase, DetailView):
    template_name = "clients/detail.html"


class ClientFormMixin(ClientBase, SuccessMessageMixin):
    form_class = ClientForm
    template_name = "form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs


class ClientCreateView(ClientFormMixin, CreateView):
    success_message = "Клиент добавлен"

    def form_valid(self, form):
        if self.request.user.role == User.Role.MANAGER:
            form.instance.manager = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title="Новый клиент", cancel_url=reverse("clients:list"))
        return ctx


class ClientUpdateView(ClientFormMixin, UpdateView):
    success_message = "Данные клиента сохранены"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title=f"Редактирование: {self.object.full_name}",
                   cancel_url=reverse("clients:detail", args=[self.object.pk]))
        return ctx


class ClientDeleteView(ClientBase, DeleteView):
    template_name = "confirm_delete.html"
    success_url = reverse_lazy("clients:list")

    def form_valid(self, form):
        messages.success(self.request, "Клиент удалён")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title="Удаление клиента", cancel_url=reverse("clients:detail", args=[self.object.pk]))
        return ctx
