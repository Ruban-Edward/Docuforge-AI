"""Shared test fixtures.

Every test run gets its own throwaway SQLite database. The environment variable
must be set before `app` is imported, because settings and the engine are
created at import time.
"""

import os
import shutil
import tempfile
from pathlib import Path

_TEST_DIR = Path(tempfile.mkdtemp(prefix="docuforge-test-"))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TEST_DIR / 'test.db'}"
os.environ["DEBUG"] = "false"
os.environ["STORAGE_ROOT"] = str(_TEST_DIR / "storage")
# Never call a real AI service from the normal test suite (backend/.env may hold a real key).
# The opt-in live test (RUN_LIVE_AI=1) keeps the key.
if os.environ.get("RUN_LIVE_AI") != "1":
    os.environ["AI_PROVIDER_API_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

ADMIN_CREDENTIALS = {"email": "admin@docuforge.ai", "password": "DocuForgeAdmin2026!"}


@pytest.fixture(scope="session")
def client():
    from app.main import app

    # The context manager runs the lifespan: migrations + seeding.
    with TestClient(app) as test_client:
        yield test_client
    shutil.rmtree(_TEST_DIR, ignore_errors=True)


@pytest.fixture
def admin_headers(client):
    resp = client.post("/api/v1/auth/login", json=ADMIN_CREDENTIALS)
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}
