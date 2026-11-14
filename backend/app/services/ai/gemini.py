"""Google Gemini provider using the REST API (generativelanguage.googleapis.com) via httpx."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.services.ai.base import AIProvider, AIProviderError, AIResponse, AIUsage

logger = logging.getLogger(__name__)

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class GeminiProvider(AIProvider):
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        fallback_models: list[str] | None = None,
        timeout_seconds: float = 60,
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,  # injectable for tests
    ):
        self.model = model
        self._models = [model, *[m for m in (fallback_models or []) if m and m != model]]
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._transport = transport

    async def generate_json(self, *, system: str, prompt: str, json_schema: dict[str, Any]) -> AIResponse:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": json_schema,
            },
        }
        for index, model in enumerate(self._models):
            try:
                data = await self._post(f"{API_BASE}/models/{model}:generateContent", body)
            except AIProviderError as exc:
                if exc.unavailable and index + 1 < len(self._models):
                    logger.warning("Gemini model %s unavailable (%s); falling back to %s", model, exc.message, self._models[index + 1])
                    continue
                raise
            return self._parse(data, model)
        raise AIProviderError("The AI service is unavailable.", unavailable=True)  # pragma: no cover

    async def _post(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        headers = {"x-goog-api-key": self._api_key, "content-type": "application/json"}
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    response = await client.post(url, json=body, headers=headers)
                except httpx.TimeoutException:
                    # Not retried: a slow request retried just makes the user wait 2-3x as long.
                    raise AIProviderError("The AI service took too long to respond. Please try again.", unavailable=True) from None
                except httpx.HTTPError as exc:
                    if attempt < self._max_retries:
                        await asyncio.sleep(2**attempt)
                        continue
                    raise AIProviderError("Could not reach the AI service.", detail=repr(exc), unavailable=True) from None

                if response.status_code == 200:
                    return response.json()
                if response.status_code in _RETRYABLE_STATUS and attempt < self._max_retries:
                    logger.warning("Gemini returned %s, retrying (attempt %s)", response.status_code, attempt + 1)
                    await asyncio.sleep(2**attempt)
                    continue
                raise self._http_error(response)
        raise AIProviderError("The AI service is unavailable.")  # pragma: no cover - loop always returns/raises

    @staticmethod
    def _http_error(response: httpx.Response) -> AIProviderError:
        detail = response.text[:1000]
        if response.status_code in (401, 403):
            return AIProviderError("The AI service rejected the API key. Check AI_PROVIDER_API_KEY.", detail)
        if response.status_code == 404:
            return AIProviderError("The configured AI model was not found. Check AI_MODEL_NAME.", detail)
        if response.status_code == 429:
            return AIProviderError("The AI service rate limit or quota was reached. Try again shortly.", detail, unavailable=True)
        if response.status_code == 400:
            return AIProviderError("The AI service rejected the request.", detail)
        return AIProviderError("The AI service is busy or unavailable. Try again shortly.", detail, unavailable=True)

    def _parse(self, data: dict[str, Any], requested_model: str) -> AIResponse:
        block_reason = (data.get("promptFeedback") or {}).get("blockReason")
        if block_reason:
            raise AIProviderError("The AI service declined to process this content.", detail=str(block_reason))
        candidates = data.get("candidates") or []
        if not candidates:
            raise AIProviderError("The AI service returned no result.", detail=str(data)[:1000])
        candidate = candidates[0]
        finish = candidate.get("finishReason")
        if finish == "MAX_TOKENS":
            raise AIProviderError("The document is too long for the AI to finish. Try splitting it.", detail=finish)
        if finish not in (None, "STOP"):
            raise AIProviderError("The AI service stopped before finishing.", detail=str(finish))
        # Skip reasoning ("thought") parts; keep only the answer.
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text.strip():
            raise AIProviderError("The AI service returned an empty result.")

        meta = data.get("usageMetadata") or {}
        usage = AIUsage(
            input_tokens=int(meta.get("promptTokenCount", 0)),
            output_tokens=int(meta.get("candidatesTokenCount", 0)) + int(meta.get("thoughtsTokenCount", 0)),
        )
        return AIResponse(
            text=text,
            model=data.get("modelVersion") or requested_model,
            usage=usage,
            request_id=data.get("responseId"),
        )
