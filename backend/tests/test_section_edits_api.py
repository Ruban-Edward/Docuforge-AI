import pytest

from tests.test_documents_api import _developer_headers
from tests.test_mapping_api import _good_response, _paste, fake_ai  # noqa: F401  (fixture)


@pytest.fixture
def dev(client, admin_headers):
    return _developer_headers(client, admin_headers)


@pytest.fixture
def mapped_doc(client, dev, fake_ai):  # noqa: F811
    fake_ai(_good_response())
    doc_id = _paste(client, dev)
    resp = client.post(f"/api/v1/documents/{doc_id}/map", headers=dev)
    assert resp.status_code == 200, resp.text
    return doc_id


def _section(body, key):
    return next(s for s in body["sections"] if s["section_key"] == key)


def test_fill_missing_required_sections_until_ready(client, dev, mapped_doc):
    base = f"/api/v1/documents/{mapped_doc}/sections"
    state = client.get(base, headers=dev).json()
    assert state["missing_required"] == ["requirements", "technical_approach"]
    assert state["ready_for_generation"] is False

    resp = client.put(f"{base}/requirements", json={"content": "  - Must not double charge  "}, headers=dev)
    assert resp.status_code == 200, resp.text
    filled = _section(resp.json(), "requirements")
    assert filled["status"] == "filled" and filled["content"] == "- Must not double charge"
    assert resp.json()["missing_required"] == ["technical_approach"]

    client.put(f"{base}/technical_approach", json={"content": "Retries with idempotency keys."}, headers=dev)
    resp = client.post(f"{base}/skip-optional", headers=dev)
    assert resp.status_code == 200
    body = resp.json()
    assert body["missing_required"] == [] and body["missing_optional"] == []
    assert body["ready_for_generation"] is True
    assert _section(body, "risks")["status"] == "skipped"
    assert _section(body, "testing")["status"] == "mapped"  # untouched AI content stays mapped


def test_editing_ai_content_marks_it_filled(client, dev, mapped_doc):
    resp = client.put(
        f"/api/v1/documents/{mapped_doc}/sections/testing", json={"content": "Unit and staging tests passed."}, headers=dev
    )
    section = _section(resp.json(), "testing")
    assert section["status"] == "filled" and section["content"] == "Unit and staging tests passed."


def test_required_sections_cannot_be_skipped(client, dev, mapped_doc):
    resp = client.post(f"/api/v1/documents/{mapped_doc}/sections/requirements/skip", headers=dev)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "SECTION_MANDATORY_CANNOT_SKIP"


def test_skip_and_restore_keep_content(client, dev, mapped_doc):
    base = f"/api/v1/documents/{mapped_doc}/sections"
    client.put(f"{base}/risks", json={"content": "- Gateway rate limits"}, headers=dev)
    skipped = client.post(f"{base}/risks/skip", headers=dev).json()
    assert _section(skipped, "risks")["status"] == "skipped"
    restored = client.post(f"{base}/risks/restore", headers=dev).json()
    assert _section(restored, "risks")["status"] == "filled"
    assert _section(restored, "risks")["content"] == "- Gateway rate limits"

    client.post(f"{base}/deployment/skip", headers=dev)
    assert _section(client.post(f"{base}/deployment/restore", headers=dev).json(), "deployment")["status"] == "missing"


def test_empty_content_rejected(client, dev, mapped_doc):
    base = f"/api/v1/documents/{mapped_doc}/sections"
    required = client.put(f"{base}/requirements", json={"content": "   "}, headers=dev)
    assert required.status_code == 422 and "mandatory" in required.json()["error"]["message"]
    optional = client.put(f"{base}/risks", json={"content": ""}, headers=dev)
    assert optional.status_code == 422 and "skip" in optional.json()["error"]["message"]


def test_unknown_section_and_unmapped_document(client, dev, mapped_doc):
    assert client.put(f"/api/v1/documents/{mapped_doc}/sections/nope", json={"content": "x"}, headers=dev).status_code == 404
    fresh = _paste(client, dev)
    assert client.post(f"/api/v1/documents/{fresh}/sections/risks/skip", headers=dev).status_code == 404


def test_other_users_cannot_edit(client, admin_headers, dev, mapped_doc):
    other = _developer_headers(client, admin_headers)
    resp = client.put(f"/api/v1/documents/{mapped_doc}/sections/risks", json={"content": "x"}, headers=other)
    assert resp.status_code == 404
