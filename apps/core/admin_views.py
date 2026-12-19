"""Дополнительные разделы админ-панели."""
from datetime import timedelta

from django import forms
from django.contrib import admin, messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import log as audit_log
from apps.campaigns.models import Campaign
from apps.clients.models import Client
from apps.feedback.models import Feedback
from apps.reports.models import Report
from apps.storage.models import StoredFile

from . import analytics as stats
from .backup import BACKUP_RE, BackupError, create_backup, list_backups
from .models import SystemSetting


def _page(request, template, title, **ctx):
    ctx.update(admin.site.each_context(request), title=title)
    return render(request, template, ctx)


def statistics(request):
    """/admin/statistics/ — сводная статистика системы."""
    since = timezone.now() - timedelta(days=7)
    size = sum(StoredFile.objects.values_list("size", flat=True))
    tables = [
        ("Пользователи", User.objects.count()), ("Кампании", Campaign.objects.count()),
        ("Клиенты", Client.objects.count()), ("Файлы", StoredFile.objects.count()),
        ("Отчёты", Report.objects.count()), ("Обращения", Feedback.objects.count()),
        ("Записи аудита", AuditLog.objects.count()),
    ]
    roles = dict(User.Role.choices)
    by_role = [(roles[r["role"]], r["n"]) for r in User.objects.values("role").annotate(n=Count("id"))]
    actions = dict(AuditLog.Action.choices)
    week = [(actions[r["action"]], r["n"]) for r in
            AuditLog.objects.filter(created_at__gte=since).values("action").annotate(n=Count("id"))]
    return _page(request, "admin/portal/statistics.html", "Статистика системы", tables=tables,
                 by_role=by_role, week=week, storage_size=size, d=stats.staff_dashboard(request.user))


def users(request):
    """/admin/users/ — управление пользователями: роль и блокировка."""
    if request.method == "POST":
        target = User.objects.filter(pk=request.POST.get("user_id")).first()
        action = request.POST.get("action")
        if target is None:
            messages.error(request, "Пользователь не найден")
        elif target.pk == request.user.pk:
            messages.error(request, "Нельзя менять собственную учётную запись из этого раздела")
        elif action == "toggle_active":
            target.is_active = not target.is_active
            target.save(update_fields=["is_active"])
            messages.success(request, f"{target.email}: {'активирован' if target.is_active else 'заблокирован'}")
        elif action == "set_role" and request.POST.get("role") in User.Role.values:
            target.role = request.POST["role"]
            target.save(update_fields=["role"])  # is_staff/is_superuser выставляет User.save()
            messages.success(request, f"{target.email}: роль изменена на «{target.get_role_display()}»")
        return redirect("admin:users")
    qs = User.objects.order_by("email")
    q, role = request.GET.get("q", "").strip(), request.GET.get("role", "")
    if q:
        qs = qs.filter(email__icontains=q)
    if role in User.Role.values:
        qs = qs.filter(role=role)
    return _page(request, "admin/portal/users.html", "Пользователи", users=qs, q=q, role=role,
                 roles=User.Role.choices)


def audit(request):
    """/admin/audit/ — журнал аудита с фильтрами."""
    qs = AuditLog.objects.select_related("user")
    g = request.GET
    if g.get("user"):
        qs = qs.filter(user__email__icontains=g["user"].strip())
    if g.get("action") in AuditLog.Action.values:
        qs = qs.filter(action=g["action"])
    if g.get("object_type"):
        qs = qs.filter(object_type__icontains=g["object_type"].strip())
    if g.get("ip"):
        qs = qs.filter(ip_address=g["ip"].strip()) if _valid_ip(g["ip"]) else qs.none()
    for key, lookup in (("date_from", "created_at__date__gte"), ("date_to", "created_at__date__lte")):
        try:
            if g.get(key):
                qs = qs.filter(**{lookup: forms.DateField().clean(g[key])})
        except forms.ValidationError:
            messages.warning(request, "Некорректная дата в фильтре")
    page = Paginator(qs, 50).get_page(g.get("page"))
    keep = "&".join(f"{k}={v}" for k, v in g.items() if k != "page" and v)
    return _page(request, "admin/portal/audit.html", "Журнал аудита", page=page, actions=AuditLog.Action.choices,
                 g=g, keep=keep)


def _valid_ip(value):
    import ipaddress
    try:
        ipaddress.ip_address(value.strip())
        return True
    except ValueError:
        return False


def backups(request):
    """/admin/backups/ — список резервных копий и ручное создание."""
    if request.method == "POST":
        try:
            path = create_backup()
            audit_log(request, AuditLog.Action.CREATE, object_type="Резервная копия", object_id=path.name,
                      object_repr=path.name)
            messages.success(request, f"Копия создана: {path.name}")
        except BackupError as e:
            messages.error(request, f"Ошибка резервного копирования: {e}")
        return redirect("admin:backups")
    return _page(request, "admin/portal/backups.html", "Резервные копии", items=list_backups())


def backup_download(request, name):
    """Скачивание копии; имя проверяется по шаблону (защита от выхода из каталога)."""
    from django.conf import settings
    path = settings.BACKUP_DIR / name
    if not BACKUP_RE.match(name) or not path.is_file():
        raise Http404
    audit_log(request, AuditLog.Action.DOWNLOAD, object_type="Резервная копия", object_id=name, object_repr=name)
    return FileResponse(open(path, "rb"), as_attachment=True, filename=name)


class SettingForm(forms.ModelForm):
    class Meta:
        model = SystemSetting
        fields = ["value"]


SettingFormSet = forms.modelformset_factory(SystemSetting, form=SettingForm, extra=0)


def settings_view(request):
    """/admin/settings/ — редактирование системных настроек."""
    formset = SettingFormSet(request.POST or None, queryset=SystemSetting.objects.all())
    if request.method == "POST" and formset.is_valid():
        formset.save()
        messages.success(request, "Настройки сохранены")
        return redirect("admin:settings")
    return _page(request, "admin/portal/settings.html", "Системные настройки", formset=formset)
