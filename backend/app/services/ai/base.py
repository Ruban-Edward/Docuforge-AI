"""Provider-independent interface for LLM calls that return structured JSON."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class AIProviderError(Exception):
    """The AI call failed. `message` is safe to show users; `detail` is for logs.
    `unavailable` means the model was overloaded/unreachable, so another model may succeed."""

    def __init__(self, message: str, detail: str = "", unavailable: bool = False):
        super().__init__(message)
        self.message = message
        self.detail = detail
        self.unavailable = unavailable


class AINotConfiguredError(AIProviderError):
    pass


@dataclass(frozen=True)
class AIUsage:
    input_tokens: int = 0
    output_tokens: int = 0  # includes any reasoning ("thinking") tokens the provider bills for

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class AIResponse:
    text: str  # raw JSON text, validated by the caller
    model: str
    usage: AIUsage
    request_id: str | None = None


class AIProvider(ABC):
    model: str

    @abstractmethod
    async def generate_json(self, *, system: str, prompt: str, json_schema: dict[str, Any]) -> AIResponse:
        """Return a response constrained to `json_schema`. Raises AIProviderError."""
