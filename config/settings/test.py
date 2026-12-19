"""Настройки для автотестов: SQLite в памяти, кэш в памяти, быстрый хешер паролей."""
import os

# Тесты не должны зависеть от локального .env и внешних сервисов
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production-0123456789abcdef")
os.environ["DB_ENGINE"] = "sqlite"
os.environ["REDIS_URL"] = ""
os.environ["LOAD_DEMO_DATA"] = "False"  # тестовая БД создаётся пустой (демо-миграция отключена)

from .base import *  # noqa: E402,F401,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
LOGGING["handlers"] = {"null": {"class": "logging.NullHandler"}}  # тесты не пишут логи и не шумят
LOGGING["root"]["handlers"] = ["null"]
