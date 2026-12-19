"""Файловое хранилище: список, загрузка, скачивание, удаление (только сотрудники)."""
import os

from django.contrib import messages
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.permissions import STAFF_ROLES, role_required
from apps.audit.models import AuditLog
from apps.audit.services import log as audit_log

from .access import files_for
from .fields import detect_mime, resolve_mime
from .forms import UploadForm


@role_required(*STAFF_ROLES)
def file_list(request):
    """Список доступных файлов с поиском по названию."""
    qs = files_for(request.user).select_related("campaign", "uploaded_by")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(title__icontains=q)
    return render(request, "storage/list.html", {"files": qs, "q": q})


@role_required(*STAFF_ROLES)
def file_upload(request):
    """Загрузка файла с проверкой MIME-типа по содержимому."""
    form = UploadForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        upload = form.cleaned_data["file"]
        obj.original_name = os.path.basename(upload.name)[:255]
        obj.size = upload.size
        obj.mime_type = resolve_mime(detect_mime(upload), upload.name)
        obj.uploaded_by = request.user
        obj.save()
        messages.success(request, "Файл загружен")
        return redirect("storage:list")
    return render(request, "form.html", {"form": form, "title": "Загрузка файла", "submit_label": "Загрузить",
                                         "cancel_url": reverse("storage:list"),
                                         "multipart": True})


@role_required(*STAFF_ROLES)
def file_download(request, pk):
    """Выдача файла с проверкой прав; недоступный файл -> 404."""
    obj = get_object_or_404(files_for(request.user), pk=pk)
    audit_log(request, AuditLog.Action.DOWNLOAD, obj)
    response = FileResponse(obj.file.open("rb"), as_attachment=True, filename=obj.original_name,
                            content_type=obj.mime_type or "application/octet-stream")
    response["X-Content-Type-Options"] = "nosniff"
    return response


@role_required(*STAFF_ROLES)
def file_delete(request, pk):
    """Удаление файла: администратор или загрузивший его пользователь."""
    obj = get_object_or_404(files_for(request.user), pk=pk)
    if request.user.role != User.Role.ADMIN and obj.uploaded_by_id != request.user.id:
        return render(request, "403.html", status=403)
    if request.method == "POST":
        obj.file.delete(save=False)  # удаляем файл с диска
        obj.delete()
        messages.success(request, "Файл удалён")
        return redirect("storage:list")
    return render(request, "confirm_delete.html", {"title": "Удаление файла", "object": obj,
                                                   "cancel_url": reverse("storage:list")})
