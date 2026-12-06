"""Provider-agnostic language model interface.

Business logic depends on the protocol below, never on a vendor SDK (ADR-0003).
A request/response pair carries only application types: messages, model id,
finish reason and token usage. Provider failures become ``LLMProviderError``.

The provider is optional by design: without a credential the platform reports
AI features as disabled and refuses to answer, rather than fabricating output.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

from app.core.config import Settings

Role = Literal["system", "user", "assistant"]
ResponseFormat = Literal["text", "json"]


@dataclass(frozen=True, slots=True)
class LLMMessage:
    """One turn in a conversation."""

    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class LLMUsage:
    """Token accounting reported by the provider, when it reports any."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class LLMRequest:
    """A single completion request."""

    messages: Sequence[LLMMessage]
    temperature: float = 0.0
    max_output_tokens: int = 2048
    response_format: ResponseFormat = "text"
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """A provider's answer with provenance."""

    text: str
    model: str
    finish_reason: str | None = None
    usage: LLMUsage = field(default_factory=LLMUsage)


@runtime_checkable
class LLMProvider(Protocol):
    """What the rest of the application is allowed to require of a model."""

    name: str

    @property
    def model(self) -> str:
        """Model identifier reported with each response."""
        ...

    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Return one completion or raise ``LLMProviderError``."""
        ...


def build_llm_provider(settings: Settings) -> LLMProvider | None:
    """Create the configured provider, or ``None`` when no credential exists.

    Importing the concrete provider lazily keeps this module free of vendor
    imports so tests and non-AI deployments never load a vendor client.
    """
    if not settings.llm_configured or settings.gemini_api_key is None:
        return None

    from app.ai.gemini import GeminiProvider

    return GeminiProvider(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
