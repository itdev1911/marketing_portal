"""Расчёт показателей для дашбордов и аналитики.

Все выборки строятся от campaigns_for/clients_for/tasks_for, поэтому менеджер видит
показатели только по своим данным. Результаты кэшируются (Redis или кэш в памяти).
"""
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.accounts.models import User
from apps.campaigns.access import campaigns_for, tasks_for
from apps.campaigns.models import Campaign, Task
from apps.clients.access import clients_for
from apps.clients.models import Client
from apps.feedback.models import Feedback
from apps.reports.models import Report
from apps.storage.models import StoredFile

CACHE_TTL = 60  # секунд: баланс между актуальностью и нагрузкой на БД


def cached(key, user, builder):
    """Кэширует результат расчёта отдельно для каждого пользователя."""
    return cache.get_or_set(f"{key}:{user.pk}:{user.role}", builder, CACHE_TTL)


def _bars(rows, value_key="n"):
    """Добавляет к строкам процент от максимума для отрисовки столбцов."""
    top = max([r[value_key] for r in rows] or [0]) or 1
    for r in rows:
        r["pct"] = round(r[value_key] / top * 100)
    return rows


def _status_rows(qs, choices):
    counts = {r["status"]: r["n"] for r in qs.values("status").annotate(n=Count("id"))}
    return _bars([{"label": label, "n": counts.get(value, 0)} for value, label in choices])


def staff_dashboard(user):
    """Показатели для администратора и менеджера."""
    def build():
        camps = campaigns_for(user)
        agg = camps.aggregate(total=Count("id"), budget=Sum("budget"), spent=Sum("spent"),
                              leads=Sum("leads_count"))
        spent, leads = agg["spent"] or 0, agg["leads"] or 0
        today = timezone.localdate()
        tasks = tasks_for(user)
        open_tasks = tasks.exclude(status=Task.Status.DONE)
        clients = clients_for(user)
        total_clients = clients.count()
        enrolled = clients.filter(status=Client.Status.ENROLLED).count()
        data = {
            "campaigns_total": agg["total"], "budget": agg["budget"] or 0, "spent": spent,
            "leads": leads, "avg_cpl": round(float(spent) / leads, 2) if leads else 0,
            "active": camps.filter(status=Campaign.Status.ACTIVE).count(),
            "campaign_status": _status_rows(camps, Campaign.Status.choices),
            "open_tasks": open_tasks.count(),
            "overdue_tasks": open_tasks.filter(due_date__lt=today).count(),
            "my_tasks": list(open_tasks.filter(assignee=user).order_by("due_date")[:5]),
            "clients_total": total_clients,
            "clients_new_30d": clients.filter(created_at__gte=timezone.now() - timedelta(days=30)).count(),
            "funnel": _status_rows(clients, Client.Status.choices),
            "conversion": round(enrolled / total_clients * 100, 1) if total_clients else 0,
        }
        if user.role == User.Role.ADMIN:
            data["system"] = {
                "users": User.objects.count(), "managers": User.objects.filter(role=User.Role.MANAGER).count(),
                "files": StoredFile.objects.count(), "reports": Report.objects.count(),
                "feedback_new": Feedback.objects.filter(status=Feedback.Status.NEW).count(),
            }
        return data

    return cached("dash_staff", user, build)


def client_dashboard(user):
    """Личный кабинет клиента: его карточка и опубликованные кампании (без финансов)."""
    profile = getattr(user, "client_profile", None)
    return {
        "profile": profile,
        "campaigns": list(campaigns_for(user).filter(status=Campaign.Status.ACTIVE)[:5]),
    }


def analytics(user):
    """Аналитика: эффективность по каналам, топ кампаний, динамика клиентов."""
    def build():
        camps = campaigns_for(user)
        channels = dict(Campaign.Channel.choices)
        by_channel = []
        for r in camps.values("channel").annotate(n=Count("id"), budget=Sum("budget"),
                                                  spent=Sum("spent"), leads=Sum("leads_count")):
            spent, leads = r["spent"] or 0, r["leads"] or 0
            by_channel.append({
                "label": channels.get(r["channel"], r["channel"]), "n": r["n"],
                "budget": r["budget"] or 0, "spent": spent, "leads": leads,
                "cpl": round(float(spent) / leads, 2) if leads else None,
            })
        by_channel.sort(key=lambda r: -r["leads"])
        _bars(by_channel, "leads")
        top = list(camps.filter(leads_count__gt=0).annotate(cpl=F("spent") / F("leads_count"))
                   .order_by("cpl")[:5])
        since = timezone.now() - timedelta(days=183)
        monthly = _bars([
            {"label": r["m"].strftime("%m.%Y"), "n": r["n"]}
            for r in clients_for(user).filter(created_at__gte=since)
            .annotate(m=TruncMonth("created_at")).values("m").annotate(n=Count("id", distinct=True)).order_by("m")
        ])
        return {"by_channel": by_channel, "top_campaigns": top, "monthly_clients": monthly}

    return cached("analytics", user, build)


# ---------- Сравнение каналов за период ----------

def _period_metrics(camps, start, end):
    """Показатели по каналам за период.

    У кампании хранятся итоговые бюджет, расход и обращения, а не помесячная динамика.
    Поэтому для периода показатели распределяются пропорционально числу дней кампании,
    попавших в период (кампания на 100 дней, 25 из них в периоде -> берётся 25 % показателей).
    Без дат берутся итоговые значения целиком.
    """
    labels = dict(Campaign.Channel.choices)
    acc = {}
    for c in camps:
        factor = 1.0
        if start or end:
            lo = max(c.start_date, start) if start else c.start_date
            hi = min(c.end_date, end) if end else c.end_date
            if hi < lo:
                continue  # кампания не пересекается с периодом
            factor = ((hi - lo).days + 1) / ((c.end_date - c.start_date).days + 1)
        a = acc.setdefault(c.channel, {"label": labels.get(c.channel, c.channel), "n": 0,
                                       "budget": 0.0, "spent": 0.0, "leads": 0.0})
        a["n"] += 1
        a["budget"] += float(c.budget) * factor
        a["spent"] += float(c.spent) * factor
        a["leads"] += c.leads_count * factor
    return acc


def _cpl(m):
    return round(m["spent"] / m["leads"], 2) if m and m["leads"] else None


def _delta(cur, prev):
    """Изменение в процентах относительно прошлого периода (None, если считать не от чего)."""
    if cur is None or not prev:
        return None
    return round((cur - prev) / prev * 100, 1)


def channel_comparison(user, start=None, end=None, compare=False):
    """Сравнение эффективности каналов за период (и с предыдущим периодом такой же длины)."""
    camps = list(campaigns_for(user))
    cur = _period_metrics(camps, start, end)
    prev, prev_period = None, None
    if compare and start and end:
        length = (end - start).days + 1
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=length - 1)
        prev, prev_period = _period_metrics(camps, prev_start, prev_end), (prev_start, prev_end)

    def make_row(label, c, p):
        row = {"label": label, "n": c["n"] if c else 0,
               "budget": round(c["budget"]) if c else 0, "spent": round(c["spent"]) if c else 0,
               "leads": round(c["leads"]) if c else 0, "cpl": _cpl(c)}
        if prev is not None:
            row.update(prev_leads=round(p["leads"]) if p else 0, prev_cpl=_cpl(p),
                       leads_delta=_delta(c["leads"] if c else 0, p["leads"] if p else 0),
                       cpl_delta=_delta(_cpl(c), _cpl(p)))
        return row

    labels = dict(Campaign.Channel.choices)
    rows = [make_row(labels.get(k, k), cur.get(k), (prev or {}).get(k)) for k in set(cur) | set(prev or {})]
    rows.sort(key=lambda r: (-r["leads"], r["label"]))
    _bars(rows, "leads")

    def merge(src):
        t = {"n": 0, "budget": 0.0, "spent": 0.0, "leads": 0.0}
        for m in src.values():
            for key in t:
                t[key] += m[key]
        return t

    total_cur = merge(cur)
    total = make_row("Итого", total_cur, merge(prev) if prev is not None else None)
    return {"rows": rows, "total": total, "start": start, "end": end, "compare": prev is not None,
            "prev_period": prev_period, "prorated": bool(start or end)}
