"""Файловое хранилище: SecureFileField, загрузка, права, скачивание."""
import io
import os

import docx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.storage.fields import OLE, detect_mime, get_extension, resolve_mime
from apps.storage.models import StoredFile

from .factories import make_campaign

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50
PDF = b"%PDF-1.4 test"


def make_docx():
    buf = io.BytesIO()
    d = docx.Document()
    d.add_paragraph("hi")
    d.save(buf)
    return buf.getvalue()


def upload(c, name, data, **extra):
    return c.post("/files/upload/", {"title": name, "file": SimpleUploadedFile(name, data), **extra})


@pytest.mark.parametrize("data,expected", [
    (PDF, "application/pdf"),
    (PNG, "image/png"),
    (b"\xff\xd8\xff\xe0" + b"0" * 20, "image/jpeg"),
    (b"GIF89a" + b"0" * 20, "image/gif"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 20, OLE),
    (b"MZ\x90\x00", "application/x-executable"),
    (b"\x7fELF\x02", "application/x-executable"),
    ("Привет".encode(), "text/plain"),
    (b"\x00\x01\x02\x03", "application/octet-stream"),
    (b"PK\x03\x04" + b"0" * 30, "application/octet-stream"),  # битый zip
])
def test_detect_mime(data, expected):
    assert detect_mime(io.BytesIO(data)) == expected


def test_detect_office_formats():
    assert detect_mime(io.BytesIO(make_docx())).endswith("wordprocessingml.document")
    import zipfile
    for folder, suffix in (("xl/", "spreadsheetml.sheet"), ("ppt/", "presentationml.presentation"), ("x/", None)):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("[Content_Types].xml" if suffix else "a.txt", "<x/>")
            z.writestr(folder + "f.xml", "<x/>")
        mime = detect_mime(io.BytesIO(buf.getvalue()))
        assert mime.endswith(suffix) if suffix else mime == "application/zip"


def test_helpers():
    assert get_extension("Report.PDF") == "pdf" and get_extension("noext") == ""
    assert resolve_mime(OLE, "a.doc") == "application/msword"
    assert resolve_mime("text/plain", "a.csv") == "text/csv"
    assert resolve_mime("application/pdf", "a.pdf") == "application/pdf"


@pytest.mark.parametrize("name,data", [
    ("a.pdf", PDF), ("b.docx", None), ("c.png", PNG), ("d.txt", "текст".encode()),
])
def test_valid_uploads_accepted(manager_c, name, data):
    data = data if data is not None else make_docx()
    assert upload(manager_c, name, data).status_code == 302
    f = StoredFile.objects.get()
    assert f.original_name == name and f.size == len(data) and f.mime_type
    stem = os.path.splitext(os.path.basename(f.file.name))[0]
    assert len(stem) == 32 and stem != os.path.splitext(name)[0]  # имя на диске — случайный uuid


@pytest.mark.parametrize("name,data", [
    ("exe_as.pdf", b"MZ\x90\x00\x03" + b"\x00" * 40),     # исполняемый файл под видом PDF
    ("png_as.pdf", PNG),                                   # несоответствие содержимого и расширения
    ("shell.php", b"<?php echo 1;"),                       # запрещённое расширение
    ("virus.exe", b"MZ.."),
    ("bin.txt", b"\x00\x01\x02\x03binary"),                # двоичные данные под видом текста
    ("fake.docx", b"PK\x03\x04" + b"0" * 30),              # не настоящий docx
    ("empty.pdf", b""),                                    # пустой файл
])
def test_forged_or_bad_files_rejected(manager_c, name, data):
    r = upload(manager_c, name, data)
    assert r.status_code == 200 and not StoredFile.objects.exists()


def test_size_limit(manager_c, settings):
    settings.MAX_UPLOAD_SIZE = 100
    r = upload(manager_c, "big.pdf", b"%PDF-" + b"0" * 500)
    assert r.status_code == 200 and "слишком большой" in r.content.decode()
    assert not StoredFile.objects.exists()


def test_download_headers_and_content(manager_c):
    upload(manager_c, "a.pdf", PDF)
    f = StoredFile.objects.get()
    r = manager_c.get(f"/files/{f.pk}/download/")
    body = b"".join(r.streaming_content)
    r.close()
    assert body == PDF and r["Content-Type"] == "application/pdf"
    assert r["X-Content-Type-Options"] == "nosniff" and "attachment" in r["Content-Disposition"]


def test_access_rules(manager_c, manager2_c, admin_c, client_c, manager):
    upload(manager_c, "a.pdf", PDF)
    f = StoredFile.objects.get()
    assert manager2_c.get(f"/files/{f.pk}/download/").status_code == 404
    r = admin_c.get(f"/files/{f.pk}/download/")
    r.close()
    assert r.status_code == 200
    assert client_c.get(f"/files/{f.pk}/download/").status_code == 403
    assert client_c.get("/files/").status_code == 403
    assert client_c.post("/files/upload/", {}).status_code == 403


def test_campaign_file_visible_to_campaign_owner_only(manager_c, manager2_c, admin_c, manager2):
    camp = make_campaign(manager2)
    upload(admin_c, "plan.pdf", PDF, campaign=camp.pk)
    f = StoredFile.objects.get()
    r = manager2_c.get(f"/files/{f.pk}/download/")
    r.close()
    assert r.status_code == 200
    assert manager_c.get(f"/files/{f.pk}/download/").status_code == 404


def test_cannot_attach_to_foreign_campaign(manager_c, manager2):
    camp = make_campaign(manager2)
    assert upload(manager_c, "a.pdf", PDF, campaign=camp.pk).status_code == 200
    assert not StoredFile.objects.exists()


def test_list_search(manager_c):
    upload(manager_c, "plan.pdf", PDF)
    assert "plan.pdf" in manager_c.get("/files/?q=plan").content.decode()
    assert "plan.pdf" not in manager_c.get("/files/?q=zzz").content.decode()


def test_delete_removes_file_from_disk(manager_c, manager2_c):
    upload(manager_c, "a.pdf", PDF)
    f = StoredFile.objects.get()
    path = f.file.path
    assert manager_c.get(f"/files/{f.pk}/delete/").status_code == 200
    assert manager2_c.post(f"/files/{f.pk}/delete/").status_code == 404
    assert manager_c.post(f"/files/{f.pk}/delete/").status_code == 302
    assert not StoredFile.objects.exists() and not os.path.exists(path)


def test_only_uploader_or_admin_can_delete(admin_c, manager_c, manager, manager2_c, manager2):
    camp = make_campaign(manager2)
    upload(admin_c, "a.pdf", PDF, campaign=camp.pk)
    f = StoredFile.objects.get()
    assert manager2_c.post(f"/files/{f.pk}/delete/").status_code == 403  # видит, но не загружал
    assert admin_c.post(f"/files/{f.pk}/delete/").status_code == 302
