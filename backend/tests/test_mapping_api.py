import asyncio
from uuid import UUID

import pytest
from sqlalchemy import select, update

from app.database import AsyncSessionLocal
from app.dependencies import get_ai_provider_dependency
from app.main import app
from app.models.audit import AIProcessingJob, AIUsageRecord
from app.models.document import DocumentSection
from app.services.ai import AIProviderError
from tests.fakes import FakeProvider, section
from tests.test_documents_api import _default_template_id, _developer_headers

NOTES = """PAY-482 retry for failed card payments

Customers saw "payment failed" when Stripe took longer than 10s.

QA
Unit tests for charge_with_retry, all green."""


def _good_response():
    return {
        "sections": [
            section("task_overview", "Adds retries for failed card payments (PAY-482).", ["PAY-482 retry for failed card payments"]),
            section("background", 'Customers saw "payment failed" when Stripe was slow.', ['Customers saw "payment failed" when Stripe took longer than 10s.']),
            section("testing", "Unit tests for charge_with_retry pass.", ["Unit tests for charge_with_retry, all green."]),
        ],
        "unmapped_content": ["Mentions a follow-up dashboard."],
    }


@pytest.fixture
def fake_ai():
    holder = {}

    def use(*responses):
        holder["provider"] = FakeProvider(*responses)
        app.dependency_overrides[get_ai_provider_dependency] = lambda: holder["provider"]
        return holder["provider"]

    yield use
    app.dependency_overrides.pop(get_ai_provider_dependency, None)


@pytest.fixture
def dev(client, admin_headers):
    return _developer_headers(client, admin_headers)


def _paste(client, headers, with_template=True):
    payload = {"content": NOTES}
    if with_template:
        payload["template_id"] = _default_template_id(client, headers)
    resp = client.post("/api/v1/documents/paste", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _db(fn):
    async def run():
        async with AsyncSessionLocal() as db:
            return await fn(db)

    return asyncio.run(run())


def test_map_persists_sections_and_reports_gaps(client, dev, fake_ai):
    fake_ai(_good_response())
    doc_id = _paste(client, dev)

    resp = client.post(f"/api/v1/documents/{doc_id}/map", headers=dev)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    statuses = {s["section_key"]: s["status"] for s in body["sections"]}
    assert len(statuses) == 11
    assert statuses["task_overview"] == statuses["background"] == statuses["testing"] == "mapped"
    assert body["missing_required"] == ["requirements", "technical_approach"]
    assert "deployment" in body["missing_optional"] and "risks" in body["missing_optional"]
    assert body["unmapped_content"] == ["Mentions a follow-up dashboard."]
    assert body["usage"] == {"input_tokens": 100, "output_tokens": 50}
    testing = next(s for s in body["sections"] if s["section_key"] == "testing")
    assert testing["evidence_verified"] is True and testing["description"]

    # Same picture when read back later (minus usage).
    again = client.get(f"/api/v1/documents/{doc_id}/sections", headers=dev).json()
    assert again["sections"] == body["sections"]
    assert again["unmapped_content"] == body["unmapped_content"]
    assert again["model"] == "fake-model"

    async def jobs_for(db):
        return (await db.scalars(select(AIProcessingJob).where(AIProcessingJob.document_id == UUID(doc_id)))).all()

    assert [j.status for j in _db(jobs_for)] == ["completed"]
    usage = _db(lambda db: db.scalar(select(AIUsageRecord).where(AIUsageRecord.request_id == "req-1")))
    assert usage is not None and usage.total_tokens == 150


def test_map_requires_a_template(client, dev, fake_ai):
    fake_ai(_good_response())
    doc_id = _paste(client, dev, with_template=False)
    assert client.post(f"/api/v1/documents/{doc_id}/map", headers=dev).status_code == 422

    template_id = _default_template_id(client, dev)
    resp = client.post(f"/api/v1/documents/{doc_id}/map", json={"template_id": template_id}, headers=dev)
    assert resp.status_code == 200, resp.text
    assert resp.json()["template_id"] == template_id


def test_remap_protects_user_work_unless_forced(client, dev, fake_ai):
    fake_ai(_good_response(), _good_response())
    doc_id = _paste(client, dev)
    assert client.post(f"/api/v1/documents/{doc_id}/map", headers=dev).status_code == 200

    async def mark_filled(db):
        await db.execute(
            update(DocumentSection)
            .where(DocumentSection.document_id == UUID(doc_id), DocumentSection.section_key == "requirements")
            .values(status="filled", content="Must not double charge.")
        )
        await db.commit()

    _db(mark_filled)
    conflict = client.post(f"/api/v1/documents/{doc_id}/map", headers=dev)
    assert conflict.status_code == 409
    forced = client.post(f"/api/v1/documents/{doc_id}/map", json={"force": True}, headers=dev)
    assert forced.status_code == 200
    assert next(s for s in forced.json()["sections"] if s["section_key"] == "requirements")["status"] == "missing"


def test_ai_failure_is_reported_and_recorded(client, dev, fake_ai):
    fake_ai(AIProviderError("The AI service is busy or unavailable. Try again shortly.", unavailable=True))
    doc_id = _paste(client, dev)

    resp = client.post(f"/api/v1/documents/{doc_id}/map", headers=dev)
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "AI_PROCESSING_FAILED"
    assert "busy" in resp.json()["error"]["message"]

    job = _db(lambda db: db.scalar(select(AIProcessingJob).where(AIProcessingJob.document_id == UUID(doc_id))))
    assert job.status == "failed" and "busy" in job.error_message
    assert client.get(f"/api/v1/documents/{doc_id}/sections", headers=dev).json()["sections"] == []


def test_map_without_ai_configured_is_503(client, dev):
    doc_id = _paste(client, dev)
    resp = client.post(f"/api/v1/documents/{doc_id}/map", headers=dev)  # real dependency, empty key in tests
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_only_the_author_can_map(client, admin_headers, dev, fake_ai):
    fake_ai(_good_response())
    doc_id = _paste(client, dev)
    other = _developer_headers(client, admin_headers)
    assert client.post(f"/api/v1/documents/{doc_id}/map", headers=other).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}/sections", headers=other).status_code == 404
