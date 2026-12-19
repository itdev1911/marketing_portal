"""Представления отчётов: список, формирование, скачивание (только сотрудники)."""
from django.contrib import messages
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.accounts.permissions import STAFF_ROLES, role_required
from apps.audit.models import AuditLog
from apps.audit.services import log as audit_log
from apps.notifications.models import Notification
from apps.notifications.services import notify

from .forms import ReportForm, ReportScheduleForm
from .generators import generate_report
from .models import Report, ReportSchedule
from .scheduling import run_schedule


def reports_for(user):
    """Администратор видит все отчёты, менеджер — только свои."""
    qs = Report.objects.select_related("created_by")
    return qs if user.role == User.Role.ADMIN else qs.filter(created_by=user)


@role_required(*STAFF_ROLES)
def report_list(request):
    """Список сформированных отчётов."""
    return render(request, "reports/list.html", {"reports": reports_for(request.user)[:50]})


@role_required(*STAFF_ROLES)
def report_create(request):
    """Формирование нового отчёта (.docx или .xlsx)."""
    form = ReportForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        report = generate_report(d["kind"], d["file_format"], request.user,
                                 d["period_start"], d["period_end"])
        notify(request.user, Notification.Type.REPORT, f"Сформирован отчёт «{report.title}»")
        messages.success(request, "Отчёт сформирован")
        return redirect("reports:list")
    return render(request, "form.html", {"form": form, "title": "Новый отчёт", "submit_label": "Сформировать",
                                         "cancel_url": reverse("reports:list")})


@role_required(*STAFF_ROLES)
def report_download(request, pk):
    """Скачивание файла отчёта с проверкой прав (чужой отчёт -> 404)."""
    report = get_object_or_404(reports_for(request.user), pk=pk)
    audit_log(request, AuditLog.Action.DOWNLOAD, report)
    filename = report.file.name.rsplit("/", 1)[-1]
    return FileResponse(report.file.open("rb"), as_attachment=True, filename=filename)


# ---------- Отчёты по расписанию ----------

def schedules_for(user):
    """Администратор видит все расписания, менеджер — только свои."""
    qs = ReportSchedule.objects.select_related("owner").prefetch_related("recipients")
    return qs if user.role == User.Role.ADMIN else qs.filter(owner=user)


@role_required(*STAFF_ROLES)
def schedule_list(request):
    """Список шаблонов отчётов по расписанию."""
    return render(request, "reports/schedules.html", {"schedules": schedules_for(request.user)})


def _save_schedule(request, form, schedule=None):
    obj = form.save(commit=False)
    if schedule is None:
        obj.owner = request.user
    obj.save()
    form.save_m2m()
    obj.reschedule()  # следующий запуск считается от текущего момента
    return obj


@role_required(*STAFF_ROLES)
def schedule_create(request):
    form = ReportScheduleForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        _save_schedule(request, form)
        messages.success(request, "Расписание создано")
        return redirect("reports:schedules")
    return render(request, "form.html", {"form": form, "title": "Новый отчёт по расписанию",
                                         "cancel_url": reverse("reports:schedules")})


@role_required(*STAFF_ROLES)
def schedule_update(request, pk):
    schedule = get_object_or_404(schedules_for(request.user), pk=pk)
    form = ReportScheduleForm(request.POST or None, instance=schedule, user=request.user)
    if request.method == "POST" and form.is_valid():
        _save_schedule(request, form, schedule)
        messages.success(request, "Расписание сохранено")
        return redirect("reports:schedules")
    return render(request, "form.html", {"form": form, "title": f"Расписание: {schedule.name}",
                                         "cancel_url": reverse("reports:schedules")})


@role_required(*STAFF_ROLES)
def schedule_delete(request, pk):
    schedule = get_object_or_404(schedules_for(request.user), pk=pk)
    if request.method == "POST":
        schedule.delete()
        messages.success(request, "Расписание удалено")
        return redirect("reports:schedules")
    return render(request, "confirm_delete.html", {"title": "Удаление расписания", "object": schedule,
                                                   "cancel_url": reverse("reports:schedules")})


@role_required(*STAFF_ROLES)
@require_POST
def schedule_toggle(request, pk):
    """Включить или выключить расписание."""
    schedule = get_object_or_404(schedules_for(request.user), pk=pk)
    schedule.is_active = not schedule.is_active
    schedule.save(update_fields=["is_active"])
    schedule.reschedule()
    messages.success(request, "Расписание включено" if schedule.is_active else "Расписание выключено")
    return redirect("reports:schedules")


@role_required(*STAFF_ROLES)
@require_POST
def schedule_run(request, pk):
    """Запустить расписание немедленно (проверка настроек)."""
    schedule = get_object_or_404(schedules_for(request.user), pk=pk)
    report = run_schedule(schedule)
    schedule.refresh_from_db()
    if report:
        messages.success(request, f"Отчёт сформирован. {schedule.last_status}")
    else:
        messages.error(request, schedule.last_status)
    return redirect("reports:schedules")
