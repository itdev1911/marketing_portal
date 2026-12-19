"""Воронка конверсии клиентов на основе истории статусов.

Этапы воронки: Новый → Контакт установлен → Подал документы → Зачислен.
«Отказ» в воронку не входит и считается отдельно (отсев).

Правила расчёта:
- клиент «дошёл» до этапа, если когда-либо имел этот статус или более поздний
  (клиент, созданный сразу со статусом «Подал документы», дошёл и до «Нового», и до «Контакта»);
- время достижения пропущенных этапов равно времени перехода, из-за этого срок на них 0 дней;
- срок этапа — среднее время от первого достижения этапа до первого достижения следующего
  (учитываются только клиенты, дошедшие до следующего этапа);
- период и кампания ограничивают когорту: берутся клиенты, добавленные в выбранный период.
"""
from collections import Counter
from datetime import datetime

from .access import clients_for
from .models import Client

STAGES = [Client.Status.NEW, Client.Status.CONTACTED, Client.Status.APPLIED, Client.Status.ENROLLED]
STAGE_LABELS = dict(Client.Status.choices)


def _events(client):
    """События клиента (статус, время) по порядку; если истории нет — по текущему статусу."""
    changes = [(c.to_status, c.changed_at) for c in client.status_changes.all()]
    return changes or [(client.status, client.created_at)]


def build_funnel(user, start=None, end=None, campaign=None):
    """Строит воронку по доступным пользователю клиентам. start/end — даты добавления клиента."""
    clients = clients_for(user).prefetch_related("status_changes")
    if start:
        clients = clients.filter(created_at__date__gte=start)
    if end:
        clients = clients.filter(created_at__date__lte=end)
    if campaign:
        clients = clients.filter(campaign=campaign)

    n = len(STAGES)
    reached = [0] * n
    durations = [[] for _ in range(n - 1)]
    total_times = []  # дни от «Нового» до «Зачислен»
    rejected = 0
    lost = Counter()  # на каком этапе клиент отказался
    total = 0

    for client in clients:
        total += 1
        first = [None] * n  # когда клиент впервые дошёл до этапа
        top = -1  # самый поздний достигнутый этап
        for status, when in _events(client):
            if status == Client.Status.REJECTED:
                continue
            idx = STAGES.index(status)
            top = max(top, idx)
            for k in range(idx + 1):
                if first[k] is None:
                    first[k] = when
        for k in range(n):
            if first[k] is not None:
                reached[k] += 1
        for k in range(n - 1):
            if first[k] is not None and first[k + 1] is not None:
                durations[k].append((first[k + 1] - first[k]).total_seconds() / 86400)
        if first[0] is not None and first[-1] is not None:
            total_times.append((first[-1] - first[0]).total_seconds() / 86400)
        if client.status == Client.Status.REJECTED:
            rejected += 1
            lost[top] += 1

    rows = []
    for k, stage in enumerate(STAGES):
        prev = reached[k - 1] if k else None
        avg = round(sum(durations[k]) / len(durations[k]), 1) if k < n - 1 and durations[k] else None
        rows.append({
            "stage": stage, "label": STAGE_LABELS[stage], "reached": reached[k],
            "pct_total": round(reached[k] / total * 100, 1) if total else 0,
            "conversion": round(reached[k] / prev * 100, 1) if prev else None,
            "lost_from_prev": (prev - reached[k]) if prev is not None else None,
            "avg_days_to_next": avg,
            "next_label": STAGE_LABELS[STAGES[k + 1]] if k < n - 1 else None,
        })
    lost_rows = [{"label": STAGE_LABELS[STAGES[i]] if i >= 0 else "Без этапа", "n": cnt}
                 for i, cnt in sorted(lost.items())]
    return {
        "total": total, "rows": rows, "rejected": rejected,
        "rejected_pct": round(rejected / total * 100, 1) if total else 0,
        "lost": lost_rows,
        "overall_conversion": round(reached[-1] / total * 100, 1) if total else 0,
        "avg_days_total": round(sum(total_times) / len(total_times), 1) if total_times else None,
    }
