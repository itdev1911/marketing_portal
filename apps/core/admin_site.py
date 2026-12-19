"""AdminSite портала: стандартная админка + разделы статистики, пользователей,
аудита, резервных копий и настроек (/admin/statistics/, /admin/users/ и т.д.)."""
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.urls import path


class PortalAdminSite(admin.AdminSite):
    site_header = "Портал маркетинга — администрирование"
    site_title = "Администрирование"
    index_title = "Управление порталом"
    index_template = "admin/portal/index.html"

    def has_permission(self, request):
        """Доступ только администраторам портала (роль admin) или суперпользователям."""
        user = request.user
        return bool(user.is_active and user.is_staff and (user.is_superuser or user.role == "admin"))

    def get_urls(self):
        from . import admin_views as v
        custom = [
            path("statistics/", self.admin_view(v.statistics), name="statistics"),
            path("users/", self.admin_view(v.users), name="users"),
            path("audit/", self.admin_view(v.audit), name="audit"),
            path("backups/", self.admin_view(v.backups), name="backups"),
            path("backups/download/<str:name>/", self.admin_view(v.backup_download), name="backup_download"),
            path("settings/", self.admin_view(v.settings_view), name="settings"),
        ]
        # Кастомные адреса идут первыми, иначе /admin/audit/ перехватит индекс приложения
        return custom + super().get_urls()
