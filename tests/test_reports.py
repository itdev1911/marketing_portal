"""Генерация отчётов .xlsx/.docx и доступ к ним."""
import io
from datetime import date

import docx
import openpyxl
import pytest

from apps.reports.generators import build_dataframe
from apps.reports.models import Report

from .factories import make_campaign, make_client_record

pytestmark = pytest.mark.django_db


@pytest.fixture
def data(manager, manager2):
    make_campaign(manager, name="Моя", budget=50000, spent=20000, leads_count=40)
    make_campaign(manager2, name="Чужая", budget=999, spent=1, leads_count=1)
    make_client_record(full_name="Иванов", manager=manager, status="enrolled")
    make_client_record(full_name="Петров", email="p@x.ru", manager=manager)


@pytest.mark.parametrize("kind", ["campaigns", "efficiency", "clients"])
@pytest.mark.parametrize("fmt", ["xlsx", "docx"])
def test_all_report_kinds_generate(manager_c, data, kind, fmt):
    r = manager_c.post("/reports/new/", {"kind": kind, "file_format": fmt})
    assert r.status_code == 302
    rep = Report.objects.get()
    assert rep.file_format == fmt and rep.file.size > 0
    assert rep.file.name.endswith("." + fmt)


def test_xlsx_content_efficiency(manager_c, data):
    manager_c.post("/reports/new/", {"kind": "efficiency", "file_format": "xlsx"})
    rep = Report.objects.get()
    wb = openpyxl.load_workbook(rep.file.path)
    assert wb.sheetnames == ["Данные", "Сводка"]
    rows = [[c.value for c in row] for row in wb["Данные"].iter_rows()]
    assert rows[1] == ["Моя", 50000, 20000, 40, 40, 500]  # освоение 40 %, 500 ₽ за обращение
    assert len(rows) == 2  # чужая кампания не попала в отчёт


def test_docx_content_and_empty_period(manager_c, data):
    manager_c.post("/reports/new/", {"kind": "campaigns", "file_format": "docx"})
    doc = docx.Document(Report.objects.get().file.path)
    cells = " ".join(c.text for row in doc.tables[0].rows for c in row.cells)
    assert "Моя" in cells and "Чужая" not in cells
    manager_c.post("/reports/new/", {"kind": "campaigns", "file_format": "docx",
                                     "period_start": "2030-01-01", "period_end": "2030-02-01"})
    empty = docx.Document(Report.objects.latest("id").file.path)
    assert any("Нет данных" in p.text for p in empty.paragraphs)


def test_period_filters_campaigns_and_clients(manager, data):
    df, _ = build_dataframe("campaigns", manager, date(2030, 1, 1), None)
    assert df.empty
    df, _ = build_dataframe("campaigns", manager, None, date(2025, 1, 1))
    assert df.empty
    df, summary = build_dataframe("clients", manager)
    assert len(df) == 2 and summary["Клиентов"] == 2 and summary["Статус «Зачислен»"] == 1
    assert build_dataframe("clients", manager, date(2100, 1, 1), None)[0].empty


def test_invalid_period_rejected(manager_c, data):
    r = manager_c.post("/reports/new/", {"kind": "campaigns", "file_format": "xlsx",
                                         "period_start": "2026-05-01", "period_end": "2026-01-01"})
    assert r.status_code == 200 and not Report.objects.exists()


def test_admin_report_includes_all_campaigns(admin_c, data):
    admin_c.post("/reports/new/", {"kind": "campaigns", "file_format": "xlsx"})
    ws = openpyxl.load_workbook(Report.objects.get().file.path)["Данные"]
    assert ws.max_row - 1 == 2


def test_download_permissions(manager_c, manager2_c, admin_c, client_c, data):
    manager_c.post("/reports/new/", {"kind": "campaigns", "file_format": "xlsx"})
    rep = Report.objects.get()
    r = manager_c.get(f"/reports/{rep.pk}/download/")
    body = b"".join(r.streaming_content)
    r.close()
    assert r.status_code == 200 and "attachment" in r["Content-Disposition"]
    assert openpyxl.load_workbook(io.BytesIO(body)).sheetnames
    assert manager2_c.get(f"/reports/{rep.pk}/download/").status_code == 404
    assert admin_c.get(f"/reports/{rep.pk}/download/").status_code == 200
    assert client_c.get(f"/reports/{rep.pk}/download/").status_code == 403
    assert client_c.get("/reports/").status_code == 403
    assert client_c.post("/reports/new/", {}).status_code == 403


def test_report_list_shows_only_own(manager_c, manager2_c, data):
    manager_c.post("/reports/new/", {"kind": "campaigns", "file_format": "xlsx"})
    assert "download" in manager_c.get("/reports/").content.decode()
    assert "download" not in manager2_c.get("/reports/").content.decode()
