#!/bin/sh
# Подготовка контейнера web: миграции и сбор статики, затем запуск основной команды.
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec "$@"
