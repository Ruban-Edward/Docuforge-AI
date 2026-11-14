"""Opt-in test against the real AI provider. Uses quota, so it is skipped by default.

Run with:  RUN_LIVE_AI=1 python -m pytest tests/test_live_ai.py -v
(reads AI_PROVIDER_API_KEY from backend/.env)
"""

import os

import pytest

from app.db.default_template import DEFAULT_SECTIONS
from app.services.ai import get_ai_provider
from app.services.extraction import extract_pasted_text
from app.services.mapping import SectionSpec, map_content
from tests.samples import SAMPLE_DEV_NOTES

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE_AI") != "1", reason="set RUN_LIVE_AI=1 to call the real AI")


async def test_live_mapping_of_messy_notes():
    specs = [SectionSpec(s["section_key"], s["title"], s["description"], s["is_required"], s["section_type"]) for s in DEFAULT_SECTIONS]
    content = extract_pasted_text(SAMPLE_DEV_NOTES, max_chars=200_000).text

    outcome = await map_content(get_ai_provider(), content, specs)
    found = {s.key: s for s in outcome.sections if s.found}

    # Clearly present in the notes:
    for key in ("task_overview", "background", "implementation_details", "testing"):
        assert key in found, f"{key} should have been found"
    # Absent from the notes: must not be invented.
    for key in ("deployment", "risks"):
        assert key not in found, f"{key} was invented: {found[key].content if key in found else ''}"
    # Every found section must be backed by quotes that really are in the notes.
    unverified = [k for k, s in found.items() if not s.evidence_verified]
    assert not unverified, f"unverified evidence for: {unverified}"
    # Technical details survive the rewrite.
    assert "charge_with_retry" in found["implementation_details"].content
    assert "0042_add_payment_attempts" in found["implementation_details"].content
