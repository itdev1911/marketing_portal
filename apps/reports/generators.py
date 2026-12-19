"""Формирование данных и файлов отчётов (.xlsx через openpyxl, .docx через python-docx).

Данные выбираются с учётом роли пользователя (менеджер видит только свои кампании
и клиентов) и собираются в таблицу pandas, из которой строится файл нужного формата.
"""
from io import BytesIO

import pandas as pd
from django.utils import timezone
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Pt
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.campaigns.access import campaigns_for
from apps.clients.access import clients_for

from .models import Report

EMPTY_TEXT = "Нет данных за выбранный период"


def _fmt_date(value):
    return value.strftime("%d.%m.%Y") if value else ""


def build_dataframe(kind, user, start=None, end=None):
    """Возвращает (DataFrame, сводка-словарь) для отчёта выбранного типа."""
    if kind in (Report.Kind.CAMPAIGNS, Report.Kind.EFFICIENCY):
        qs = campaigns_for(user).select_related("manager")
        if start:
            qs = qs.filter(end_date__gte=start)  # кампания пересекает период
        if end:
            qs = qs.filter(start_date__lte=end)
        if kind == Report.Kind.CAMPAIGNS:
            rows = [{
                "Название": c.name, "Канал": c.get_channel_display(), "Статус": c.get_status_display(),
                "Начало": _fmt_date(c.start_date), "Окончание": _fmt_date(c.end_date),
                "Бюджет, ₽": float(c.budget), "Менеджер": c.manager.email,
            } for c in qs]
            df = pd.DataFrame(rows, columns=["Название", "Канал", "Статус", "Начало", "Окончание",
                                             "Бюджет, ₽", "Менеджер"])
            return df, {"Кампаний": len(df), "Общий бюджет, ₽": round(float(df["Бюджет, ₽"].sum()), 2)}
        rows = []
        for c in qs:
            rows.append({
                "Название": c.name, "Бюджет, ₽": float(c.budget), "Расход, ₽": float(c.spent),
                "Освоение бюджета, %": round(float(c.spent / c.budget * 100), 1) if c.budget else 0.0,
                "Обращений": c.leads_count,
                "Стоимость обращения, ₽": round(float(c.cost_per_lead), 2) if c.cost_per_lead else 0.0,
            })
        cols = ["Название", "Бюджет, ₽", "Расход, ₽", "Освоение бюджета, %", "Обращений", "Стоимость обращения, ₽"]
        df = pd.DataFrame(rows, columns=cols)
        spent, leads = float(df["Расход, ₽"].sum()), int(df["Обращений"].sum())
        return df, {
            "Кампаний": len(df), "Общий бюджет, ₽": round(float(df["Бюджет, ₽"].sum()), 2),
            "Израсходовано, ₽": round(spent, 2), "Обращений всего": leads,
            "Средняя стоимость обращения, ₽": round(spent / leads, 2) if leads else 0.0,
        }

    # Клиентская база
    qs = clients_for(user).select_related("campaign", "manager")
    if start:
        qs = qs.filter(created_at__date__gte=start)
    if end:
        qs = qs.filter(created_at__date__lte=end)
    rows = [{
        "ФИО": c.full_name, "Email": c.email, "Телефон": c.phone, "Город": c.city,
        "Программа": c.program, "Статус": c.get_status_display(), "Источник": c.get_source_display(),
        "Кампания": c.campaign.name if c.campaign else "", "Добавлен": _fmt_date(c.created_at),
    } for c in qs]
    df = pd.DataFrame(rows, columns=["ФИО", "Email", "Телефон", "Город", "Программа", "Статус",
                                     "Источник", "Кампания", "Добавлен"])
    summary = {"Клиентов": len(df)}
    if len(df):
        for status, n in df["Статус"].value_counts().items():
            summary[f"Статус «{status}»"] = int(n)
    return df, summary


def _period_text(start, end):
    if start or end:
        return f"Период: {_fmt_date(start) or '…'} — {_fmt_date(end) or '…'}"
    return "Период: за всё время"


def make_xlsx(title, df, summary, start, end):
    """Собирает .xlsx: лист «Данные» с форматированием и лист «Сводка»."""
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Данные", index=False)
        ws = writer.sheets["Данные"]
        header_fill = PatternFill("solid", fgColor="1F4E8C")
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for idx, col in enumerate(df.columns, start=1):
            longest = max([len(str(col))] + [len(str(v)) for v in df[col]]) if len(df) else len(str(col))
            ws.column_dimensions[get_column_letter(idx)].width = min(max(longest + 2, 10), 50)
        ws.freeze_panes = "A2"
        summary_df = pd.DataFrame(
            [("Отчёт", title), ("Период", _period_text(start, end).replace("Период: ", ""))]
            + list(summary.items()),
            columns=["Показатель", "Значение"],
        )
        summary_df.to_excel(writer, sheet_name="Сводка", index=False)
        ws2 = writer.sheets["Сводка"]
        ws2.column_dimensions["A"].width = 36
        ws2.column_dimensions["B"].width = 36
        for cell in ws2[1]:
            cell.font = Font(bold=True)
    return buf.getvalue()


def make_docx(title, df, summary, start, end, author):
    """Собирает .docx: заголовок, параметры, сводка и таблица данных."""
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    doc.add_heading(title, level=1)
    doc.add_paragraph(_period_text(start, end))
    doc.add_paragraph(f"Сформировал: {author}, {timezone.localtime():%d.%m.%Y %H:%M}")
    doc.add_heading("Сводка", level=2)
    for key, value in summary.items():
        doc.add_paragraph(f"{key}: {value}", style="List Bullet")
    doc.add_heading("Данные", level=2)
    if df.empty:
        doc.add_paragraph(EMPTY_TEXT)
    else:
        table = doc.add_table(rows=1, cols=len(df.columns))
        table.style = "Table Grid"
        for i, col in enumerate(df.columns):
            cell = table.rows[0].cells[i]
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(col))
            run.bold = True
            run.font.size = Pt(9)
        for row in df.itertuples(index=False):
            cells = table.add_row().cells
            for i, value in enumerate(row):
                cells[i].text = ""
                cells[i].paragraphs[0].add_run(str(value)).font.size = Pt(9)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_report(kind, file_format, user, start=None, end=None):
    """Формирует отчёт, сохраняет файл и запись Report. Возвращает Report."""
    from django.core.files.base import ContentFile

    df, summary = build_dataframe(kind, user, start, end)
    title = f"{Report.Kind(kind).label} от {timezone.localtime():%d.%m.%Y %H:%M}"
    if file_format == Report.Format.XLSX:
        content = make_xlsx(title, df, summary, start, end)
    else:
        content = make_docx(title, df, summary, start, end, user.email)
    filename = f"report_{kind}_{timezone.localtime():%Y%m%d_%H%M%S}.{file_format}"
    report = Report(title=title, kind=kind, file_format=file_format,
                    period_start=start, period_end=end, created_by=user)
    report.file.save(filename, ContentFile(content), save=True)
    return report
