"""A scripted AI provider for tests."""

from __future__ import annotations

import json
from typing import Any

from app.services.ai import AIProvider, AIProviderError, AIResponse, AIUsage


class FakeProvider(AIProvider):
    """Returns queued responses in order. Queue dicts (sent as JSON), raw strings, or exceptions."""

    def __init__(self, *responses: Any, model: str = "fake-model"):
        self.model = model
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    async def generate_json(self, *, system: str, prompt: str, json_schema: dict[str, Any]) -> AIResponse:
        self.calls.append({"system": system, "prompt": prompt, "json_schema": json_schema})
        if not self.responses:
            raise AIProviderError("FakeProvider has no more responses")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        text = item if isinstance(item, str) else json.dumps(item)
        return AIResponse(text=text, model=self.model, usage=AIUsage(100, 50), request_id="req-1")


def section(key: str, content: str = "", evidence: list[str] | None = None, confidence: str = "high") -> dict:
    return {
        "section_key": key,
        "evidence": evidence or [],
        "found": bool(content),
        "content": content,
        "confidence": confidence,
    }
