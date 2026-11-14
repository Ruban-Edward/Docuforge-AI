import json

import httpx
import pytest

from app.services.ai import AIProviderError, GeminiProvider


def _ok(text='{"a": 1}', **extra):
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "content": {"parts": [{"text": "thinking...", "thought": True}, {"text": text}]},
                    "finishReason": "STOP",
                }
            ],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "thoughtsTokenCount": 7},
            "modelVersion": "gemini-test-001",
            "responseId": "resp-1",
            **extra,
        },
    )


class Recorder:
    """httpx transport that replays scripted responses and records requests."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_seconds):
        return None

    monkeypatch.setattr("app.services.ai.gemini.asyncio.sleep", instant)


def _provider(recorder, **kwargs):
    return GeminiProvider("test-key", "gemini-a", transport=httpx.MockTransport(recorder), **kwargs)


async def _call(provider):
    return await provider.generate_json(system="sys", prompt="hello", json_schema={"type": "object"})


async def test_builds_structured_request_and_parses_answer():
    recorder = Recorder(_ok())
    result = await _call(_provider(recorder))

    request = recorder.requests[0]
    assert request.url.path.endswith("/models/gemini-a:generateContent")
    assert request.headers["x-goog-api-key"] == "test-key"
    assert "key=" not in str(request.url)  # key travels in a header, never in the URL (logs)
    body = json.loads(request.content)
    assert body["systemInstruction"]["parts"][0]["text"] == "sys"
    assert body["contents"][0]["parts"][0]["text"] == "hello"
    assert body["generationConfig"] == {"responseMimeType": "application/json", "responseJsonSchema": {"type": "object"}}

    assert result.text == '{"a": 1}'  # thought part skipped
    assert result.model == "gemini-test-001"
    assert (result.usage.input_tokens, result.usage.output_tokens) == (10, 12)  # thinking tokens billed as output
    assert result.request_id == "resp-1"


async def test_retries_transient_errors():
    recorder = Recorder(httpx.Response(503), httpx.Response(429), _ok())
    result = await _call(_provider(recorder))
    assert result.text == '{"a": 1}' and len(recorder.requests) == 3


async def test_falls_back_to_next_model_when_primary_is_overloaded():
    recorder = Recorder(httpx.Response(503), httpx.Response(503), httpx.Response(503), _ok())
    result = await _call(_provider(recorder, fallback_models=["gemini-b"]))
    assert [r.url.path.rsplit("/", 1)[1] for r in recorder.requests] == [
        "gemini-a:generateContent",
        "gemini-a:generateContent",
        "gemini-a:generateContent",
        "gemini-b:generateContent",
    ]
    assert result.text == '{"a": 1}'


async def test_timeout_falls_back_without_retrying_same_model():
    recorder = Recorder(httpx.ReadTimeout("slow"), _ok())
    await _call(_provider(recorder, fallback_models=["gemini-b"]))
    assert [r.url.path.rsplit("/", 1)[1] for r in recorder.requests] == [
        "gemini-a:generateContent",
        "gemini-b:generateContent",
    ]


async def test_bad_key_does_not_fall_back():
    recorder = Recorder(httpx.Response(403, text="denied"))
    with pytest.raises(AIProviderError) as exc:
        await _call(_provider(recorder, fallback_models=["gemini-b"]))
    assert "API key" in exc.value.message and not exc.value.unavailable
    assert len(recorder.requests) == 1


@pytest.mark.parametrize(
    "response, fragment",
    [
        (httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}), "declined"),
        (httpx.Response(200, json={"candidates": []}), "no result"),
        (httpx.Response(200, json={"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]}), "too long"),
        (httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": " "}]}}]}), "empty"),
        (httpx.Response(404, text="nope"), "AI_MODEL_NAME"),
    ],
)
async def test_unusable_responses_raise_clear_errors(response, fragment):
    with pytest.raises(AIProviderError) as exc:
        await _call(_provider(Recorder(response)))
    assert fragment in exc.value.message
