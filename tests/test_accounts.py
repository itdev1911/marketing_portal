"""Аутентификация, регистрация, роли и тестовые учётные записи."""
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.http import HttpResponse
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory

from apps.accounts.models import User
from apps.accounts.permissions import can_see_budget, role_required
from apps.clients.models import Client

from .factories import PASSWORD

pytestmark = pytest.mark.django_db


def test_login_success(anon, manager):
    r = anon.post("/accounts/login/", {"username": manager.email, "password": PASSWORD})
    assert r.status_code == 302 and r.url == "/"
    assert "_auth_user_id" in anon.session


def test_login_wrong_password(anon, manager):
    r = anon.post("/accounts/login/", {"username": manager.email, "password": "bad"})
    assert r.status_code == 200 and "_auth_user_id" not in anon.session


def test_logout_requires_post(manager_c):
    assert manager_c.get("/accounts/logout/").status_code == 405
    r = manager_c.post("/accounts/logout/")
    assert r.status_code == 302 and "_auth_user_id" not in manager_c.session


def test_authenticated_user_skips_login_page(manager_c):
    assert manager_c.get("/accounts/login/").status_code == 302


REG = {"email": "new@example.com", "first_name": "Иван", "last_name": "Петров",
       "password1": "Str0ng!pass77", "password2": "Str0ng!pass77", "consent": "on"}


def test_register_creates_client_with_profile(anon):
    r = anon.post("/accounts/register/", REG)
    assert r.status_code == 302
    u = User.objects.get(email="new@example.com")
    assert u.role == User.Role.CLIENT
    profile = Client.objects.get(user=u)
    assert profile.consent_given and profile.full_name == "Петров Иван"


def test_register_cannot_choose_role(anon):
    anon.post("/accounts/register/", {**REG, "role": "admin"})
    assert User.objects.get(email="new@example.com").role == User.Role.CLIENT


def test_register_requires_consent(anon):
    data = {k: v for k, v in REG.items() if k != "consent"}
    assert anon.post("/accounts/register/", data).status_code == 200
    assert not User.objects.filter(email="new@example.com").exists()


def test_register_redirects_authenticated(manager_c):
    assert manager_c.get("/accounts/register/").status_code == 302


def test_profile_requires_login(anon, client_c):
    assert anon.get("/accounts/profile/").status_code == 302
    assert b"client@example.com" in client_c.get("/accounts/profile/").content


def test_role_required_decorator(manager, client_user):
    @role_required(User.Role.MANAGER)
    def view(request):
        return HttpResponse("ok")

    rf = RequestFactory()
    req = rf.get("/")
    req.user = manager
    assert view(req).status_code == 200
    req.user = client_user
    with pytest.raises(PermissionDenied):
        view(req)


def test_can_see_budget(admin, manager, client_user):
    from django.contrib.auth.models import AnonymousUser
    assert can_see_budget(admin) and can_see_budget(manager)
    assert not can_see_budget(client_user) and not can_see_budget(AnonymousUser())


def test_create_test_users_command(settings):
    settings.DEBUG = True
    call_command("create_test_users")
    for email, pw, role in [("admin@example.com", "admin123", "admin"),
                            ("manager@example.com", "manager123", "manager"),
                            ("client@example.com", "client123", "client")]:
        u = User.objects.get(email=email)
        assert u.role == role and u.check_password(pw)
    call_command("create_test_users")  # повторный запуск идемпотентен
    assert User.objects.count() == 3


def test_create_test_users_refused_in_production(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("create_test_users")
