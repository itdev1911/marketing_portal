#!/usr/bin/env python
"""Точка входа для административных команд Django."""
import os
import sys
from pathlib import Path


def main():
    # .env читается до выбора настроек, чтобы DJANGO_SETTINGS_MODULE можно было задать в нём
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
    # По умолчанию используем настройки для разработки
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
