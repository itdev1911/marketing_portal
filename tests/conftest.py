"""Общие фикстуры: пользователи трёх ролей, клиенты браузера, изоляция файлов и кэша."""
import pytest
from django.core.cache import cache
from django.test import Client

from apps.accounts.models import User

from .factories import make_user


@pytest.fixture(autouse=True)
def isolate(settings, tmp_path):
    """Каждый тест работает с временными каталогами и чистым кэшем."""
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.BACKUP_DIR = tmp_path / "backups"
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin(db):
    return make_user("admin@example.com", User.Role.ADMIN)


@pytest.fixture
def manager(db):
    return make_user("manager@example.com", User.Role.MANAGER)


@pytest.fixture
def manager2(db):
    return make_user("manager2@example.com", User.Role.MANAGER)


@pytest.fixture
def client_user(db):
    return make_user("client@example.com", User.Role.CLIENT)


def logged_in(user):
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture
def admin_c(admin):
    return logged_in(admin)


@pytest.fixture
def manager_c(manager):
    return logged_in(manager)


@pytest.fixture
def manager2_c(manager2):
    return logged_in(manager2)


@pytest.fixture
def client_c(client_user):
    return logged_in(client_user)


@pytest.fixture
def anon():
    return Client()
