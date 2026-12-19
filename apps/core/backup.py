"""Резервное копирование БД: PostgreSQL (pg_dump) и SQLite (встроенный backup API)."""
import os
import re
import sqlite3
import subprocess

from django.conf import settings
from django.utils import timezone

BACKUP_RE = re.compile(r"^backup_\d{8}_\d{6}\.(sqlite3|dump)$")


class BackupError(Exception):
    """Не удалось создать резервную копию."""


def list_backups():
    """Список копий (новые первыми): [(имя, размер, дата изменения)]."""
    d = settings.BACKUP_DIR
    if not d.exists():
        return []
    items = []
    for p in d.iterdir():
        if p.is_file() and BACKUP_RE.match(p.name):
            st = p.stat()
            items.append((p.name, st.st_size, timezone.datetime.fromtimestamp(st.st_mtime, timezone.get_current_timezone())))
    return sorted(items, key=lambda x: x[0], reverse=True)


def rotate(keep=None):
    """Удаляет старые копии, оставляя последние keep штук."""
    keep = settings.BACKUP_KEEP if keep is None else keep
    for name, _, _ in list_backups()[keep:]:
        (settings.BACKUP_DIR / name).unlink(missing_ok=True)


def create_backup(keep=None):
    """Создаёт резервную копию БД и возвращает путь к файлу."""
    settings.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    db = settings.DATABASES["default"]
    if "sqlite3" in db["ENGINE"]:
        path = settings.BACKUP_DIR / f"backup_{stamp}.sqlite3"
        src, dst = sqlite3.connect(db["NAME"]), sqlite3.connect(path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
    else:
        path = settings.BACKUP_DIR / f"backup_{stamp}.dump"
        env = {**os.environ, "PGPASSWORD": db.get("PASSWORD", "")}  # пароль не попадает в командную строку
        cmd = ["pg_dump", "-h", db["HOST"], "-p", str(db["PORT"]), "-U", db["USER"],
               "-F", "c", "-f", str(path), db["NAME"]]
        try:
            subprocess.run(cmd, env=env, check=True, capture_output=True, timeout=600)
        except FileNotFoundError as e:
            raise BackupError("Утилита pg_dump не найдена (установите postgresql-client)") from e
        except subprocess.CalledProcessError as e:
            path.unlink(missing_ok=True)
            raise BackupError(e.stderr.decode(errors="replace")[:500]) from e
    rotate(keep)
    return path
