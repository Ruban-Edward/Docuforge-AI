from pathlib import Path
from uuid import uuid4

import pytest

from app.config import settings
from tests.samples import make_docx

PASTED = "# Login Bug Fix\n\nUsers were logged out early.\n\n## Testing\n\nAdded a regression test."


def _developer_headers(client, admin_headers):
    """Create a fresh developer account and return its auth headers."""
    suffix = uuid4().hex[:8]
    user = {
        "email": f"dev-{suffix}@example.com",
        "username": f"dev_{suffix}",
        "password": "DevPassword123!",
        "role_name": "developer",
    }
    resp = client.post("/api/v1/users", json=user, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    login = client.post("/api/v1/auth/login", json={"email": user["email"], "password": user["password"]})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture
def dev_headers(client, admin_headers):
    return _developer_headers(client, admin_headers)


def _default_template_id(client, headers):
    templates = client.get("/api/v1/templates", headers=headers).json()
    return next(t["id"] for t in templates if t["code"] == "DEV-TASK-DOC")


def test_paste_creates_document_with_outline(client, dev_headers):
    resp = client.post("/api/v1/documents/paste", json={"content": PASTED}, headers=dev_headers)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["source_type"] == "paste"
    assert body["status"] == "draft"
    assert body["title"] == "Login Bug Fix"  # falls back to the first heading
    assert body["outline"] == [{"level": 1, "text": "Login Bug Fix"}, {"level": 2, "text": "Testing"}]
    assert body["word_count"] > 0

    fetched = client.get(f"/api/v1/documents/{body['id']}", headers=dev_headers)
    assert fetched.status_code == 200
    assert fetched.json()["content"] == PASTED


def test_paste_with_template_records_published_version(client, dev_headers):
    template_id = _default_template_id(client, dev_headers)
    resp = client.post(
        "/api/v1/documents/paste",
        json={"content": "Some notes", "title": "My task", "template_id": template_id},
        headers=dev_headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["template_id"] == template_id
    assert body["template_version_id"] is not None
    assert body["title"] == "My task"


def test_paste_with_unknown_template_is_404(client, dev_headers):
    resp = client.post(
        "/api/v1/documents/paste", json={"content": "x", "template_id": str(uuid4())}, headers=dev_headers
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "TEMPLATE_NOT_FOUND"


def test_upload_docx_stores_original_and_extracts(client, dev_headers):
    data = make_docx(lambda doc: (doc.add_heading("Approach", 1), doc.add_paragraph("Used a queue.")))
    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("cache_fix.docx", data, "application/octet-stream")},
        headers=dev_headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["source_type"] == "upload"
    assert body["title"] == "cache fix"
    assert body["content"] == "# Approach\n\nUsed a queue."
    stored = list((Path(settings.STORAGE_ROOT) / "uploads").glob("*.docx"))
    assert any(path.read_bytes() == data for path in stored)


def test_upload_rejects_disguised_file(client, dev_headers):
    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("report.pdf", b"not a pdf at all", "application/pdf")},
        headers=dev_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INVALID_FILE_TYPE"


def test_upload_size_limit(client, dev_headers, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 0)
    resp = client.post(
        "/api/v1/documents/upload", files={"file": ("a.txt", b"hello", "text/plain")}, headers=dev_headers
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_extracted_text_limit(client, dev_headers, monkeypatch):
    monkeypatch.setattr(settings, "MAX_EXTRACTED_CHARS", 10)
    resp = client.post("/api/v1/documents/paste", json={"content": "word " * 50}, headers=dev_headers)
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "CONTENT_TOO_LARGE"


def test_documents_are_private_to_their_author(client, admin_headers, dev_headers):
    doc_id = client.post("/api/v1/documents/paste", json={"content": "secret notes"}, headers=dev_headers).json()["id"]
    other_dev = _developer_headers(client, admin_headers)

    assert client.get(f"/api/v1/documents/{doc_id}", headers=other_dev).status_code == 404
    assert all(d["id"] != doc_id for d in client.get("/api/v1/documents", headers=other_dev).json())
    assert any(d["id"] == doc_id for d in client.get("/api/v1/documents", headers=dev_headers).json())
    assert client.get(f"/api/v1/documents/{doc_id}", headers=admin_headers).status_code == 200


def test_documents_require_authentication(client):
    assert client.post("/api/v1/documents/paste", json={"content": "x"}).status_code == 401
    assert client.get("/api/v1/documents").status_code == 401
