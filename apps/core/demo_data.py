"""Демонстрационные данные портала (пользователи, кампании, задачи, клиенты, история, расписание).

Модуль работает с «реестром приложений» (`state_apps`): в миграции ему передаётся
исторический реестр, в командах — обычный `django.apps.apps`. Поэтому модели берутся через
`state_apps.get_model(...)`, а не импортируются напрямую. Все операции идемпотентны
(`get_or_create`), повторный запуск дубликатов не создаёт.

Внимание: создаются учётные записи с ИЗВЕСТНЫМИ паролями (admin123 и т.д.) — только для разработки
и демонстрации. Миграция `core.0002_demo_data` загружает их лишь при DEBUG=True или LOAD_DEMO_DATA=True.
"""
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.utils import timezone

# email, пароль, роль, имя, фамилия
USERS = [
    ("admin@example.com", "admin123", "admin", "Админ", "Админов"),
    ("manager@example.com", "manager123", "manager", "Мария", "Менеджерова"),
    ("client@example.com", "client123", "client", "Клим", "Клиентов"),
    ("manager2@example.com", "manager2123", "manager", "Пётр", "Второв"),
]

# название, канал, статус, бюджет, расход, обращений, email менеджера
CAMPAIGNS = [
    ("День открытых дверей (весна)", "event", "active", 120000, 85000, 64, "manager@example.com"),
    ("Таргетированная реклама ВКонтакте", "social", "active", 90000, 61000, 120, "manager@example.com"),
    ("Контекстная реклама «Бакалавриат»", "context", "completed", 150000, 148000, 210, "manager@example.com"),
    ("Email-рассылка абитуриентам", "email", "planned", 15000, 0, 0, "manager@example.com"),
    ("Черновик: летняя кампания", "other", "draft", 200000, 0, 0, "manager@example.com"),
    ("Наружная реклама (метро и остановки)", "offline", "active", 300000, 120000, 35, "manager2@example.com"),
]

# кампания (индекс), название, приоритет, статус, email исполнителя, срок (дней от сегодня или None)
TASKS = [
    (0, "Подготовить баннеры", "high", "in_progress", "manager@example.com", 3),
    (0, "Согласовать программу мероприятия", "medium", "todo", "admin@example.com", -2),  # просрочена
    (1, "Настроить аудитории", "medium", "done", "manager@example.com", None),
    (1, "Подготовить креативы", "high", "todo", "manager@example.com", 5),
    (2, "Подвести итоги кампании", "low", "in_progress", "admin@example.com", 10),
]

# ФИО, статус, источник, кампания (индекс), email менеджера
CLIENTS = [
    ("Иванов Иван Иванович", "applied", "site", 0, "manager@example.com"),
    ("Петрова Анна Сергеевна", "enrolled", "event", 0, "manager@example.com"),
    ("Сидоров Алексей Олегович", "new", "social", 1, "manager@example.com"),
    ("Кузнецова Мария Павловна", "contacted", "ad", 2, "manager@example.com"),
    ("Смирнов Дмитрий Андреевич", "new", "site", 5, "manager2@example.com"),
    ("Орлов Павел Николаевич", "rejected", "ad", 1, "manager@example.com"),
]

CLIENT_USER_NAME = "Клиентов Клим"  # профиль клиента для учётной записи client@example.com

# ФИО -> этапы [(статус, сколько дней назад)]: для демонстрации воронки и сроков
HISTORY = {
    "Иванов Иван Иванович": [("new", 30), ("contacted", 26), ("applied", 18)],
    "Петрова Анна Сергеевна": [("new", 45), ("contacted", 40), ("applied", 30), ("enrolled", 21)],
    "Сидоров Алексей Олегович": [("new", 5)],
    "Кузнецова Мария Павловна": [("new", 20), ("contacted", 12)],
    "Смирнов Дмитрий Андреевич": [("new", 10)],
    "Орлов Павел Николаевич": [("new", 25), ("contacted", 20), ("rejected", 15)],
    CLIENT_USER_NAME: [("new", 3)],
}

SCHEDULE_NAME = "Еженедельный отчёт по эффективности кампаний"

FEEDBACK = [
    ("Анна Смирнова", "anna@example.com", "Дни открытых дверей",
     "Здравствуйте! Подскажите, когда пройдёт следующий день открытых дверей и нужна ли регистрация?"),
    ("Игорь Петров", "igor@example.com", "Стоимость обучения",
     "Добрый день. Где можно посмотреть стоимость обучения на программе «Менеджмент»?"),
]


def load_demo_data(state_apps, only_if_empty=False, today=None, now=None):
    """Создаёт демонстрационные данные. Возвращает True, если данные создавались.

    only_if_empty=True — ничего не делать, если в базе уже есть кампании (чужие данные не трогаем).
    """
    get = state_apps.get_model
    User, Campaign, Task = get("accounts", "User"), get("campaigns", "Campaign"), get("campaigns", "Task")
    Client, Change = get("clients", "Client"), get("clients", "ClientStatusChange")
    Schedule, Notification, Feedback = (get("reports", "ReportSchedule"), get("notifications", "Notification"),
                                        get("feedback", "Feedback"))
    if only_if_empty and Campaign.objects.exists():
        return False
    now = now or timezone.now()
    today = today or timezone.localdate(now)

    users = {}
    for email, password, role, first, last in USERS:
        users[email], _ = User.objects.get_or_create(email=email, defaults=dict(
            role=role, first_name=first, last_name=last, password=make_password(password), is_active=True,
            is_staff=role == "admin", is_superuser=role == "admin"))  # права админки — только у роли admin

    campaigns = []
    for i, (name, channel, status, budget, spent, leads, owner) in enumerate(CAMPAIGNS):
        camp, _ = Campaign.objects.get_or_create(name=name, defaults=dict(
            channel=channel, status=status, budget=budget, spent=spent, leads_count=leads,
            manager=users[owner], description="Демонстрационная запись.",
            start_date=today - timedelta(days=60 - i * 10), end_date=today + timedelta(days=30 + i * 10)))
        campaigns.append(camp)

    for idx, title, priority, status, assignee, due in TASKS:
        Task.objects.get_or_create(campaign=campaigns[idx], title=title, defaults=dict(
            assignee=users[assignee], priority=priority, status=status,
            due_date=today + timedelta(days=due) if due is not None else None))

    for i, (name, status, source, camp_idx, owner) in enumerate(CLIENTS):
        Client.objects.get_or_create(full_name=name, defaults=dict(
            email=f"abit{i}@example.com", phone=f"+7 900 000-00-0{i}", city="Москва", program="Менеджмент",
            status=status, source=source, campaign=campaigns[camp_idx], manager=users[owner],
            consent_given=True))
    Client.objects.get_or_create(user=users["client@example.com"], defaults=dict(
        full_name=CLIENT_USER_NAME, email="client@example.com", source="site", consent_given=True))

    _fill_history(Client, Change, now)

    schedule, created = Schedule.objects.get_or_create(
        owner=users["admin@example.com"], name=SCHEDULE_NAME,
        defaults=dict(kind="efficiency", file_format="xlsx", frequency="weekly", weekday=0, run_hour=8,
                      send_email=False))  # без email, чтобы не шуметь в консоли
    if created:
        from apps.reports.scheduling import compute_next_run
        schedule.recipients.set([users["admin@example.com"]])
        schedule.next_run_at = compute_next_run(schedule, now)
        schedule.save(update_fields=["next_run_at"])

    for user, kind, text in [
        (users["manager@example.com"], "task", "Вам назначена задача «Подготовить баннеры» (День открытых дверей (весна))"),
        (users["manager@example.com"], "campaign", "Создана кампания «Таргетированная реклама ВКонтакте»"),
        (users["admin@example.com"], "campaign", "Создана кампания «Контекстная реклама «Бакалавриат»»"),
        (users["admin@example.com"], "task", "Вам назначена задача «Подвести итоги кампании»"),
    ]:
        Notification.objects.get_or_create(user=user, type=kind, message=text)

    for name, email, subject, message in FEEDBACK:
        Feedback.objects.get_or_create(email=email, subject=subject,
                                       defaults=dict(name=name, message=message, status="new"))
    return True


def _fill_history(Client, Change, now):
    """Записывает историю статусов с осмысленными датами и выставляет дату добавления клиента.

    С обычными моделями сигнал уже создал одну запись «появился в статусе» — она заменяется.
    Клиент, у которого история уже богаче (правили вручную), пропускается.
    """
    for name, steps in HISTORY.items():
        client = Client.objects.filter(full_name=name).first()
        if client is None or client.status_changes.count() > 1:
            continue
        client.status_changes.all().delete()
        previous = ""
        for status, days_ago in steps:
            Change.objects.create(client=client, from_status=previous, to_status=status,
                                  changed_at=now - timedelta(days=days_ago))
            previous = status
        Client.objects.filter(pk=client.pk).update(created_at=now - timedelta(days=steps[0][1]))


def remove_demo_data(state_apps):
    """Удаляет демо-записи по их именам (откат миграции). Прочие данные не затрагиваются."""
    get = state_apps.get_model
    emails = [u[0] for u in USERS]
    get("reports", "ReportSchedule").objects.filter(name=SCHEDULE_NAME).delete()
    get("feedback", "Feedback").objects.filter(email__in=[f[1] for f in FEEDBACK]).delete()
    get("notifications", "Notification").objects.filter(user__email__in=emails).delete()
    get("clients", "Client").objects.filter(
        full_name__in=[c[0] for c in CLIENTS] + [CLIENT_USER_NAME]).delete()
    get("campaigns", "Campaign").objects.filter(name__in=[c[0] for c in CAMPAIGNS]).delete()  # задачи — каскадом
    # Учётные записи, у которых остались свои кампании (PROTECT), не удаляем — откат не должен падать
    get("accounts", "User").objects.filter(email__in=emails, campaigns__isnull=True).delete()
