"""AI provider selection. Routes depend on `get_ai_provider`, so tests can override it."""

from __future__ import annotations

from app.config import settings
from app.services.ai.base import AINotConfiguredError, AIProvider, AIProviderError, AIResponse, AIUsage
from app.services.ai.gemini import GeminiProvider

__all__ = [
    "AINotConfiguredError",
    "AIProvider",
    "AIProviderError",
    "AIResponse",
    "AIUsage",
    "GeminiProvider",
    "get_ai_provider",
]


def get_ai_provider() -> AIProvider:
    provider = settings.AI_PROVIDER.strip().lower()
    if not settings.AI_PROVIDER_API_KEY:
        raise AINotConfiguredError("AI is not configured on the server (AI_PROVIDER_API_KEY is empty).")
    if provider == "gemini":
        return GeminiProvider(
            api_key=settings.AI_PROVIDER_API_KEY,
            model=settings.AI_MODEL_NAME,
            fallback_models=settings.AI_FALLBACK_MODELS,
            timeout_seconds=settings.AI_REQUEST_TIMEOUT_SECONDS,
        )
    raise AINotConfiguredError(f"Unsupported AI_PROVIDER '{settings.AI_PROVIDER}'. Supported: gemini.")
