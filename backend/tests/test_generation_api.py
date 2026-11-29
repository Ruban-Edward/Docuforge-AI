import io

import pytest
from docx import Document

from tests.samples import make_docx
from tests.test_documents_api import _default_template_id, _developer_headers
from tests.test_mapping_api import _good_response, _paste, fake_ai  # noqa: F401  (fixture)


@pytest.fixture
def dev(client, admin_headers):
    return _developer_headers(client, admin_headers)


@pytest.fixture
def mapped_doc(client, dev, fake_ai):  # noqa: F811
    fake_ai(_good_response())
    doc_id = _paste(client, dev)
    assert client.post(f"/api/v1/documents/{doc_id}/map", headers=dev).status_code == 200
    return doc_id


def _complete(client, headers, doc_id):
    base = f"/api/v1/documents/{doc_id}/sections"
    client.put(f"{base}/requirements", json={"content": "- Must not double charge"}, headers=headers)
    client.put(f"{base}/technical_approach", json={"content": "Retries with **idempotency** keys."}, headers=headers)
    state = client.post(f"{base}/skip-optional", headers=headers).json()
    assert state["ready_for_generation"] is True


def test_generate_requires_complete_sections(client, dev, mapped_doc):
    resp = client.post(f"/api/v1/documents/{mapped_doc}/generate", headers=dev)
    assert resp.status_code == 409
    assert resp.json()["error"]["details"]["missing_required"] == ["requirements", "technical_approach"]


def test_generate_requires_mapping(client, dev):
    doc_id = _paste(client, dev)
    assert client.post(f"/api/v1/documents/{doc_id}/generate", headers=dev).status_code == 422


def test_generate_download_and_versioning(client, dev, mapped_doc):
    _complete(client, dev, mapped_doc)

    first = client.post(f"/api/v1/documents/{mapped_doc}/generate", headers=dev)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["version_number"] == 1
    assert body["section_count"] == 5  # 3 mapped + 2 filled; 6 optional skipped
    assert body["file_name"].endswith(" v1.docx")

    download = client.get(f"/api/v1/documents/{mapped_doc}/versions/1/download", headers=dev)
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument")
    assert "attachment" in download.headers["content-disposition"]
    doc = Document(io.BytesIO(download.content))
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings == [
        "1. Task Overview",
        "2. Background and Problem Statement",
        "3. Requirements and Acceptance Criteria",
        "4. Technical Approach",
        "5. Testing",
    ]
    assert not any("Risks" in h for h in headings)  # skipped sections are left out

    pdf_download = client.get(f"/api/v1/documents/{mapped_doc}/versions/1/pdf", headers=dev)
    assert pdf_download.status_code == 200
    assert pdf_download.headers["content-type"].startswith("application/pdf")
    assert "pdf" in pdf_download.headers["content-disposition"].lower()
    assert pdf_download.content.startswith(b"%PDF-")

    assert client.get(f"/api/v1/documents/{mapped_doc}", headers=dev).json()["status"] == "generated"

    client.put(f"/api/v1/documents/{mapped_doc}/sections/testing", json={"content": "Updated tests."}, headers=dev)
    second = client.post(f"/api/v1/documents/{mapped_doc}/generate", headers=dev).json()
    assert second["version_number"] == 2
    versions = client.get(f"/api/v1/documents/{mapped_doc}/versions", headers=dev).json()
    assert [v["version_number"] for v in versions] == [2, 1]
    assert client.get(f"/api/v1/documents/{mapped_doc}/versions/9/download", headers=dev).status_code == 404


def test_other_users_cannot_generate_or_download(client, admin_headers, dev, mapped_doc):
    _complete(client, dev, mapped_doc)
    client.post(f"/api/v1/documents/{mapped_doc}/generate", headers=dev)
    other = _developer_headers(client, admin_headers)
    assert client.post(f"/api/v1/documents/{mapped_doc}/generate", headers=other).status_code == 404
    assert client.get(f"/api/v1/documents/{mapped_doc}/versions/1/download", headers=other).status_code == 404


def test_submit_review_and_resolve(client, admin_headers, dev, mapped_doc):
    _complete(client, dev, mapped_doc)
    generated = client.post(f"/api/v1/documents/{mapped_doc}/generate", headers=dev)
    assert generated.status_code == 201

    submitted = client.post(f"/api/v1/documents/{mapped_doc}/submit-review", headers=dev)
    assert submitted.status_code == 201
    review = submitted.json()
    assert review["status"] == "pending"
    assert review["version_id"] is not None

    duplicate = client.post(f"/api/v1/documents/{mapped_doc}/submit-review", headers=dev)
    assert duplicate.status_code == 409

    resolved = client.post(
        f"/api/v1/documents/{mapped_doc}/reviews/{review['id']}/resolve",
        json={"status": "approved", "comment": "Looks good"},
        headers=admin_headers,
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "approved"
    assert resolved.json()["comment"] == "Looks good"

    detail = client.get(f"/api/v1/documents/{mapped_doc}", headers=dev)
    assert detail.json()["status"] == "approved"
    assert detail.json()["review_status"] == "approved"


def _default_version(client, headers):
    template_id = _default_template_id(client, headers)
    version = client.get(f"/api/v1/templates/{template_id}/versions", headers=headers).json()[0]
    return template_id, version["id"]


def test_admin_base_document_styles_generated_files(client, admin_headers, dev, mapped_doc):
    template_id, version_id = _default_version(client, admin_headers)
    url = f"/api/v1/templates/{template_id}/versions/{version_id}/base-document"

    def base(document):
        document.sections[0].header.paragraphs[0].text = "ACME Corp - Internal"

    try:
        upload = client.post(url, files={"file": ("acme.docx", make_docx(base), "application/octet-stream")}, headers=admin_headers)
        assert upload.status_code == 200, upload.text
        assert upload.json()["file_url"].startswith("templates/")

        _complete(client, dev, mapped_doc)
        client.post(f"/api/v1/documents/{mapped_doc}/generate", headers=dev)
        content = client.get(f"/api/v1/documents/{mapped_doc}/versions/1/download", headers=dev).content
        assert Document(io.BytesIO(content)).sections[0].header.paragraphs[0].text == "ACME Corp - Internal"
    finally:
        reset = client.delete(url, headers=admin_headers)  # keep other tests on the default styling
        assert reset.status_code == 200 and reset.json()["file_url"] is None


def test_base_document_upload_validation_and_permissions(client, admin_headers, dev):
    template_id, version_id = _default_version(client, admin_headers)
    url = f"/api/v1/templates/{template_id}/versions/{version_id}/base-document"
    good = make_docx(lambda d: None)

    assert client.post(url, files={"file": ("x.docx", good, "application/octet-stream")}, headers=dev).status_code == 403
    bad = client.post(url, files={"file": ("x.docx", b"not a docx", "application/octet-stream")}, headers=admin_headers)
    assert bad.status_code == 422
    wrong_ext = client.post(url, files={"file": ("x.pdf", good, "application/pdf")}, headers=admin_headers)
    assert wrong_ext.status_code == 422
