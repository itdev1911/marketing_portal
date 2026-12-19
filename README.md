# Портал отдела маркетинга (ЧОУ ВО «МУ им. С.Ю. Витте»)

Корпоративный веб-портал, разработанный для выпускной квалификационной работы
«Автоматизация бизнес-процессов отдела маркетинга». Портал автоматизирует пять задач:

1. **Реестр рекламных кампаний** и задач по ним.
2. **Клиентская база** (абитуриенты) с воронкой статусов.
3. **Отчёты** в форматах `.docx` и `.xlsx`.
4. **Защищённое файловое хранилище** с проверкой типа файла по содержимому.
5. **Разграничение прав** по трём ролям: администратор, менеджер, клиент.

Дополнительно: дашборды и аналитика, **канбан-доска задач**, **воронка конверсии клиентов с историей
статусов**, **сравнение каналов за период**, **отчёты по расписанию**, уведомления, форма обратной связи
с защитой от спама, журнал аудита, админ-разделы (статистика, пользователи, аудит, резервные копии, настройки).

## Технологии

Python 3.11 · Django 4.2 · PostgreSQL 15 · Redis 7 (кэш) · HTML/CSS/JavaScript без фреймворков ·
openpyxl, python-docx, pandas · Nginx + Gunicorn · Docker (опционально).

> Проект разрабатывался и проверялся на Python 3.13 с Django 4.2.30 (SQLite для тестов).
> Рекомендуемая по ВКР версия — Python 3.11; запуск на 3.11 и работа с PostgreSQL/Redis
> проверяются при развёртывании (см. раздел «Что проверено»).

## Роли и права

| Раздел | Администратор | Менеджер | Клиент |
|---|---|---|---|
| Кампании | все: просмотр, создание, правка, удаление | только свои (чужие — 404) | только опубликованные, **без бюджета и расходов** |
| Задачи и доска задач | все | по своим кампаниям | не видит |
| Клиентская база, история статусов, воронка | все | закреплённые за ним и с его кампаний | нет доступа (403) |
| Отчёты | все, формирует по всем данным | свои, по своим данным | нет доступа (403) |
| Отчёты по расписанию | все расписания, любые получатели из сотрудников | только свои; получатели — он сам и администраторы | нет доступа (403) |
| Файлы | все | загруженные им и файлы его кампаний | нет доступа (403) |
| Дашборд / аналитика | по всем данным | по своим данным | личный кабинет |
| Админ-панель `/admin/` | да | нет | нет |
| Обратная связь | да | да | да (и без входа) |

Права реализованы в `apps/accounts/permissions.py` и функциях `*_for(user)` в `access.py`
каждого приложения: выборка данных ограничивается на уровне запроса, поэтому чужие записи
недоступны ни в списках, ни по прямой ссылке.

## Дополнительные возможности

### Канбан-доска задач (`/campaigns/tasks/board/`)
Три колонки: «К выполнению», «В работе», «Выполнена». Карточки переносятся мышью (HTML5 drag & drop на чистом
JavaScript, `static/js/board.js`); статус сохраняется на сервере запросом POST с CSRF-токеном, при ошибке карточка
возвращается на место. Запасной способ для клавиатуры и сенсорных экранов — выбор статуса в списке на карточке.
Фильтры: по кампании и «только мои». Менеджер видит задачи своих кампаний, чужая задача недоступна (404).
Порядок карточек внутри колонки не запоминается (сортировка по сроку).

### История статусов и воронка конверсии (`/analytics/funnel/`)
Каждое добавление клиента и каждая смена статуса автоматически записываются (`ClientStatusChange`: что было, что
стало, кто изменил, когда); история видна в карточке клиента. Воронка строится по этапам
«Новый → Контакт установлен → Подал документы → Зачислен» и показывает: сколько клиентов дошло до этапа,
процент от всех, конверсию с предыдущего этапа, отсев, **средний срок до следующего этапа** и общий срок до
зачисления. «Отказ» считается отдельно с указанием этапа, на котором клиент ушёл. Фильтры: период добавления
клиентов и кампания-источник.
Правила расчёта: клиент «дошёл» до этапа, если имел этот или более поздний статус; пропущенные этапы получают время
перехода (срок на них 0 дней). Клиенты, добавленные до появления истории, получают одну запись на момент добавления
(миграция `0003`), поэтому сроки по ним показывают только последующие изменения.

### Сравнение каналов за период (`/analytics/`)
Выбор дат «с — по» и флажок «Сравнить с предыдущим периодом» (период такой же длины непосредственно перед
выбранным). Таблица по каналам: кампании, бюджет, расход, обращения, стоимость обращения и, при сравнении,
изменение обращений и стоимости в процентах.
**Важно для методики:** у кампании хранятся итоговые бюджет, расход и обращения, а не помесячная динамика,
поэтому для периода показатели распределяются **пропорционально числу дней кампании, попавших в период**
(кампания на 100 дней, 25 из них в периоде — берётся 25 % показателей). Это оценка, а не факт по дням; на странице
об этом написано. Без выбора дат показываются итоговые значения.

### Отчёты по расписанию (`/reports/schedules/`)
Шаблон задаёт тип отчёта, формат (.xlsx/.docx), периодичность (ежедневно, еженедельно с днём недели, ежемесячно
с числом 1–28), час запуска и получателей. Запуск выполняет команда
```bash
python manage.py run_scheduled_reports
```
которую нужно вызывать раз в час (systemd-таймер `deploy/marketing-portal-reports.timer`, cron, планировщик
заданий Windows или сервис `scheduler` в docker compose). Отчёт формируется за прошедший период (день / последние
7 дней / прошлый месяц), сохраняется в разделе «Отчёты», получатели получают уведомление и письмо с файлом во
вложении. Данные строятся от имени владельца расписания (менеджер получает только свои). Сбой почты не отменяет
сформированный отчёт, ошибка и результат последнего запуска видны в списке; кнопка «Запустить сейчас» проверяет
настройки. Для писем должен быть настроен SMTP (`EMAIL_*` в `.env`); в режиме разработки письма выводятся в консоль.

## Структура проекта

```
config/              настройки (base / development / production / test), urls, wsgi
apps/
  accounts/          пользователь (вход по email, роль), аутентификация, права
  campaigns/         кампании и задачи
  clients/           клиентская база
  reports/           генерация .docx/.xlsx
  storage/           файловое хранилище, SecureFileField
  feedback/          форма обратной связи
  notifications/     уведомления
  audit/             журнал аудита
  core/              главная, дашборды, аналитика, админ-разделы, резервное копирование
templates/, static/  шаблоны и статика
tests/               автотесты (pytest)
deploy/              конфиги systemd, Nginx, Docker
```

## Быстрый запуск локально

> Подробная пошаговая инструкция для Windows с примером сценария показа на защите — в файле [ЗАПУСК.md](ЗАПУСК.md).

Требуется Python 3.11+ и Git. Для самого быстрого старта БД PostgreSQL не нужна — можно SQLite.

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
**Linux / macOS:**
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Откройте `.env` и задайте:
- `SECRET_KEY` — любая длинная строка (генерация: `python -c "import secrets; print(secrets.token_urlsafe(64))"`);
- для запуска без PostgreSQL: `DB_ENGINE=sqlite` и пустой `REDIS_URL=` (кэш будет в памяти).

Дальше:
```bash
python manage.py migrate
python manage.py runserver
```
Портал откроется на http://127.0.0.1:8000/. **После первого `migrate` база уже заполнена демо-данными**
(см. ниже), отдельные команды запускать не нужно.

### Демо-данные и тестовые учётные записи

Миграция `apps/core/migrations/0002_demo_data.py` при первом `migrate` создаёт:

| Что | Сколько |
|---|---|
| Пользователи | 4 (таблица ниже) |
| Рекламные кампании | 6 (разные каналы и статусы, одна принадлежит второму менеджеру) |
| Задачи | 5 (во всех колонках доски, одна просрочена) |
| Клиенты | 7 (в разных статусах, один в отказе) с историей статусов (15 записей) |
| Отчёт по расписанию | 1 (еженедельный, для администратора) |
| Уведомления и обращения | 4 и 2 |

| Роль | Email | Пароль |
|---|---|---|
| Администратор | admin@example.com | admin123 |
| Менеджер | manager@example.com | manager123 |
| Клиент | client@example.com | client123 |
| Второй менеджер | manager2@example.com | manager2123 |

Второй менеджер и его кампания нужны, чтобы показывать, что менеджер не видит чужие данные.

**Безопасность.** Это учётные записи с известными паролями, поэтому загрузка управляется переменной
`LOAD_DEMO_DATA` в `.env`: не задана — данные создаются только при `DEBUG=True` (то есть в разработке,
`config.settings.development`); `True` — создаются всегда (например, для демонстрационного стенда);
`False` — не создаются никогда. **На сервере (`production`) по умолчанию данные не создаются** — администратора
там создают командой `createsuperuser`. Если в базе уже есть кампании, миграция ничего не добавляет, откат
миграции (`migrate core 0001`) удаляет только демо-записи.

Команды `create_test_users` (сброс паролей тестовых учёток) и `seed_demo_data` (дозагрузка демо-данных в уже
существующую базу) остаются для удобства и работают только при `DEBUG=True`.

### Работа с PostgreSQL локально

```sql
CREATE USER marketing WITH PASSWORD 'ваш-пароль';
CREATE DATABASE marketing_portal OWNER marketing;
```
В `.env`: `DB_ENGINE=postgresql`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST=localhost`.
Redis (по желанию): `REDIS_URL=redis://127.0.0.1:6379/1`.

## Переменные окружения

Полный список с комментариями — в [.env.example](.env.example). Основные:

| Переменная | Назначение |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.development` (локально) / `config.settings.production` (сервер) |
| `SECRET_KEY` | секретный ключ (обязателен, в Git не хранится) |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | домены портала |
| `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | база данных |
| `REDIS_URL` | кэш Redis (пусто — кэш в памяти) |
| `MAX_UPLOAD_SIZE_MB` | максимальный размер файла (по умолчанию 10) |
| `BACKUP_DIR`, `BACKUP_KEEP` | каталог и число хранимых резервных копий |
| `TRUST_X_FORWARDED_FOR` | `True` за Nginx: реальный IP клиента берётся из заголовка |
| `HTTPS_ENABLED` | `True` в боевой среде (редирект на HTTPS, защищённые cookie, HSTS) |

## Тесты

```bash
python -m coverage run -m pytest
python -m coverage report
```
Тесты используют `config/settings/test.py` (SQLite в памяти, `.env` не нужен).
Набор: 258 тестов, покрытие `apps/` — 98 % (порог 80 % задан в `.coveragerc`).
Проверяются модели, представления, разграничение доступа (менеджер не видит чужие кампании,
клиент не видит бюджет), отчёты, загрузка поддельных файлов, аудит, резервные копии.

## Основные адреса

| Адрес | Назначение |
|---|---|
| `/` | главная: гость / дашборд сотрудника / кабинет клиента |
| `/accounts/login/`, `/accounts/register/` | вход, регистрация клиента |
| `/campaigns/`, `/clients/`, `/reports/`, `/files/` | основные разделы |
| `/analytics/`, `/analytics/funnel/` | аналитика (сравнение каналов), воронка конверсии |
| `/campaigns/tasks/board/` | канбан-доска задач |
| `/reports/schedules/` | отчёты по расписанию |
| `/notifications/`, `/feedback/` | уведомления, обратная связь |
| `/admin/` | админ-панель |
| `/admin/statistics/`, `/admin/users/`, `/admin/audit/`, `/admin/backups/`, `/admin/settings/` | разделы администратора |

## Безопасность

- Секреты (`SECRET_KEY`, пароли БД) хранятся только в `.env`; без `SECRET_KEY` проект не запускается.
- CSRF-защита на всех формах; выход из системы — только POST.
- Файлы проходят проверку: белый список расширений, лимит размера и соответствие содержимого
  расширению (сигнатуры). Переименованный `.exe` под видом `.pdf` отклоняется. На диске файл
  хранится под случайным именем. Выдача только через представление с проверкой прав,
  заголовки `Content-Disposition: attachment` и `X-Content-Type-Options: nosniff`.
- Каталог `media/` не раздаётся веб-сервером напрямую (в конфигах Nginx он закрыт).
- Журнал аудита фиксирует входы (включая неудачные), создание, изменение и удаление объектов,
  скачивания и формирование отчётов, с IP-адресом. Записи нельзя изменить или удалить в админке.
- В production включены HTTPS-редирект, HSTS, защищённые cookie, запрет встраивания во фреймы.
- **152-ФЗ.** Персональные данные абитуриентов хранятся в БД на сервере вуза; доступ разграничен
  ролями, у клиента фиксируется согласие на обработку (`Client.consent_given`), доступ к данным
  журналируется. Организационные меры (политика обработки ПДн, уведомление Роскомнадзора,
  модель угроз) в код не входят и оформляются вузом отдельно.

## Резервное копирование

Команда создаёт копию БД и удаляет старые (по умолчанию хранится 14 последних):
```bash
python manage.py backup_db [--keep 14]
```
SQLite копируется встроенным механизмом, PostgreSQL — через `pg_dump` (нужен пакет
`postgresql-client`). Копии лежат в `BACKUP_DIR` и доступны в `/admin/backups/` (создание
вручную и скачивание). Файлы из `media/` в копию БД не входят — копируйте каталог отдельно
(например, `rsync`).

Восстановление PostgreSQL: `pg_restore -h localhost -U marketing -d marketing_portal --clean backup_ГГГГММДД_ЧЧММСС.dump`.

---

## Развёртывание на Ubuntu 22.04

Ниже — установка на чистый сервер. Домен `portal.example.ru` и пароли замените своими.
Команды выполняются от пользователя с `sudo`.

### 1. Пакеты и Python 3.11

В Ubuntu 22.04 по умолчанию Python 3.10; 3.11 ставится из PPA deadsnakes.
```bash
sudo apt update && sudo apt install -y software-properties-common git nginx
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt install -y python3.11 python3.11-venv python3.11-dev build-essential libpq-dev
```

### 2. PostgreSQL 15

В стандартных репозиториях Ubuntu 22.04 версия 14; версию 15 даёт репозиторий PostgreSQL (PGDG).
Код проекта совместим и с 14, поэтому при отсутствии требования строго «15» можно взять
`sudo apt install -y postgresql postgresql-client`.
```bash
sudo apt install -y curl ca-certificates
sudo install -d /usr/share/postgresql-common/pgdg
sudo curl -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc --fail https://www.postgresql.org/media/keys/ACCC4CF8.asc
sudo sh -c 'echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" > /etc/apt/sources.list.d/pgdg.list'
sudo apt update && sudo apt install -y postgresql-15 postgresql-client-15

sudo -u postgres psql -c "CREATE USER marketing WITH PASSWORD 'ПАРОЛЬ_БД';"
sudo -u postgres psql -c "CREATE DATABASE marketing_portal OWNER marketing;"
```

### 3. Redis 7

В Ubuntu 22.04 из стандартных репозиториев ставится Redis 6; 7-я версия — из репозитория Redis.
```bash
sudo apt install -y lsb-release gpg
curl -fsSL https://packages.redis.io/gpg | sudo gpg --dearmor -o /usr/share/keyrings/redis-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/redis-archive-keyring.gpg] https://packages.redis.io/deb $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/redis.list
sudo apt update && sudo apt install -y redis
sudo systemctl enable --now redis-server
```
Redis слушает только `127.0.0.1` (значение по умолчанию) — наружу не открывайте.

### 4. Код проекта

```bash
sudo useradd --system --create-home --shell /bin/bash portal
sudo mkdir -p /srv/marketing-portal && sudo chown portal:portal /srv/marketing-portal
sudo -u portal git clone https://gitflic.ru/project/ВАШ_ЛОГИН/marketing-portal.git /srv/marketing-portal
cd /srv/marketing-portal
sudo -u portal python3.11 -m venv venv
sudo -u portal venv/bin/pip install -r requirements.txt
```

### 5. Настройка `.env`

```bash
sudo -u portal cp .env.example .env
sudo -u portal python3.11 -c "import secrets; print(secrets.token_urlsafe(64))"   # скопируйте в SECRET_KEY
sudo -u portal nano .env
sudo chmod 600 /srv/marketing-portal/.env
```
Для сервера задайте:
```
DJANGO_SETTINGS_MODULE=config.settings.production
SECRET_KEY=<сгенерированный ключ>
ALLOWED_HOSTS=portal.example.ru
CSRF_TRUSTED_ORIGINS=https://portal.example.ru
DB_ENGINE=postgresql
DB_NAME=marketing_portal
DB_USER=marketing
DB_PASSWORD=<ПАРОЛЬ_БД>
DB_HOST=localhost
REDIS_URL=redis://127.0.0.1:6379/1
TRUST_X_FORWARDED_FOR=True
HTTPS_ENABLED=True
```

### 6. Миграции, статика, администратор

```bash
cd /srv/marketing-portal
sudo -u portal venv/bin/python manage.py migrate
sudo -u portal venv/bin/python manage.py collectstatic --noinput
sudo -u portal venv/bin/python manage.py createsuperuser     # email и пароль администратора
sudo -u portal venv/bin/python manage.py check --deploy
sudo -u portal mkdir -p media backups logs
sudo chmod 750 media backups
```
`manage.py` читает `.env` сам, поэтому `DJANGO_SETTINGS_MODULE` из файла применяется и к командам.
Пользователь, созданный `createsuperuser`, получает роль «Администратор». Остальных
пользователей создаёт администратор в `/admin/users/`, клиенты регистрируются сами.

### 7. Gunicorn как systemd-сервис

```bash
sudo cp deploy/marketing-portal.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now marketing-portal
sudo systemctl status marketing-portal
```
Сервис запускается от пользователя `portal`, сокет `/run/marketing-portal/gunicorn.sock`
доступен Nginx через группу `www-data`. Журнал: `journalctl -u marketing-portal -f`.

### 8. Nginx как reverse proxy

```bash
sudo cp deploy/nginx-marketing-portal.conf /etc/nginx/sites-available/marketing-portal
sudo nano /etc/nginx/sites-available/marketing-portal      # замените portal.example.ru
sudo ln -s /etc/nginx/sites-available/marketing-portal /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```
Конфиг отдаёт `/static/` напрямую, **закрывает `/media/`** (файлы отдаёт только Django после
проверки прав) и передаёт реальный IP клиента. Чтобы Nginx мог читать статику, у каталога
`/srv/marketing-portal` должны быть права на вход для группы/остальных (`sudo chmod o+x /srv /srv/marketing-portal`),
при этом `.env`, `media` и `backups` остаются закрытыми.

### 9. HTTPS (Let's Encrypt)

Домен должен указывать на сервер (DNS A-запись), порты 80 и 443 открыты.
```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d portal.example.ru
sudo systemctl status certbot.timer          # автоматическое продление
```
Certbot добавит HTTPS-блок и редирект. После этого убедитесь, что в `.env` стоят
`HTTPS_ENABLED=True` и `CSRF_TRUSTED_ORIGINS=https://portal.example.ru`, и перезапустите сервис:
`sudo systemctl restart marketing-portal`.

### 10. Ежедневное резервное копирование

```bash
sudo cp deploy/marketing-portal-backup.service deploy/marketing-portal-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now marketing-portal-backup.timer
systemctl list-timers marketing-portal-backup.timer
sudo systemctl start marketing-portal-backup.service      # пробный запуск
```

### 10а. Отчёты по расписанию

Таймер раз в час запускает `run_scheduled_reports`; сам отчёт формируется в час, указанный в расписании.
```bash
sudo cp deploy/marketing-portal-reports.service deploy/marketing-portal-reports.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now marketing-portal-reports.timer
sudo systemctl start marketing-portal-reports.service      # пробный запуск
```
Для отправки писем заполните `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
`DEFAULT_FROM_EMAIL` в `.env` и перезапустите сервис.

### 11. Файрвол

```bash
sudo ufw allow OpenSSH && sudo ufw allow "Nginx Full" && sudo ufw enable
```
Порты PostgreSQL (5432) и Redis (6379) наружу не открывайте.

### Обновление версии

```bash
cd /srv/marketing-portal
sudo -u portal git pull
sudo -u portal venv/bin/pip install -r requirements.txt
sudo -u portal venv/bin/python manage.py migrate
sudo -u portal venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart marketing-portal
```

---

## Развёртывание в Docker (опционально)

Стенд из четырёх контейнеров: `web` (Gunicorn), `db` (PostgreSQL 15), `redis` (Redis 7), `nginx`.
Нужны Docker и Docker Compose.

```bash
cp .env.docker.example .env        # заполните SECRET_KEY и DB_PASSWORD
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```
Портал: http://localhost/. При старте контейнера `web` автоматически выполняются миграции и
`collectstatic`. Данные лежат в томах `pgdata`, `media`, `backups`.

Стенд работает по http (`HTTPS_ENABLED=False`) — это только для демонстрации. Для боевого
использования поставьте сертификат (например, внешний Nginx с certbot перед контейнерами или
монтирование сертификатов в контейнер `nginx`) и верните `HTTPS_ENABLED=True`.
Резервная копия в контейнере: `docker compose exec web python manage.py backup_db`.
Сервис `scheduler` раз в час запускает отчёты по расписанию (`run_scheduled_reports`); для отправки писем
добавьте настройки `EMAIL_*` в `.env`.

## Работа с Git и GitFlic

Рабочий процесс — feature branching: каждая задача разрабатывается в отдельной ветке,
в `main` попадает через merge request после проверки.

Первая публикация проекта (репозиторий создаётся в веб-интерфейсе GitFlic):
```bash
git init -b main
git add .
git commit -m "Первоначальная версия портала отдела маркетинга"
git remote add origin https://gitflic.ru/project/ВАШ_ЛОГИН/marketing-portal.git
git push -u origin main
```
Новая задача:
```bash
git switch -c feature/название-задачи
# ... правки и тесты ...
git add -A && git commit -m "Добавлен фильтр кампаний по каналу"
git push -u origin feature/название-задачи     # затем merge request в GitFlic
```
Файлы `.env`, `media/`, `db.sqlite3`, `venv/` в репозиторий не попадают (см. `.gitignore`).

## Что проверено, а что нет

Проверено автоматически (258 тестов, SQLite): модели, представления всех ролей, права доступа,
генерация и содержимое отчётов, загрузка поддельных файлов, журнал аудита, админ-разделы,
резервные копии SQLite, проверка `check --deploy`.

**Не проверялось в среде разработки** и требует контрольного прогона на сервере:
запуск на Python 3.11, работа с настоящими PostgreSQL 15 и Redis 7, вызов `pg_dump`,
сборка Docker-образа и `docker compose`, конфиги systemd и Nginx, выпуск сертификата,
внешний вид страниц в браузере.

## Ограничения

- Проверка файлов основана на сигнатурах и не заменяет антивирус: корректный по формату
  документ с вредоносным содержимым будет принят.
- Старые записи журнала аудита автоматически не удаляются.
- Показатели дашбордов кэшируются на 60 секунд (`CACHE_TTL` в `apps/core/analytics.py`).
- Уведомления отображаются в интерфейсе; отправка на email не реализована.
