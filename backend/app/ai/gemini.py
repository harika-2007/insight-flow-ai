"""Google Gemini implementation of the LLM provider protocol.

The provider talks to the public Generative Language REST API over ``httpx``
rather than a vendor SDK: the surface used here is two fields wide, and keeping
it explicit means timeouts, retries and error translation stay visible.

The API key is read from settings and sent as the ``x-goog-api-key`` header. It
is never logged, returned in a response, or written to the database.
"""

from __future__ import annotations

import asyncio
from typing import Any, Final

import httpx

from app.ai.provider import LLMMessage, LLMRequest, LLMResponse, LLMUsage
from app.core.errors import LLMProviderError
from app.core.logging import get_logger

logger = get_logger(__name__)

GEMINI_ENDPOINT: Final = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

#: Transient statuses worth one quick retry; everything else fails fast.
RETRYABLE_STATUS: Final[frozenset[int]] = frozenset({429, 500, 502, 503, 504})
MAX_ATTEMPTS: Final = 2
_BODY_PREVIEW_CHARS: Final = 300


class GeminiProvider:
    """Call Gemini's ``generateContent`` endpoint."""

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("GeminiProvider requires a non-empty API key")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds
        self._transport = transport

    @property
    def model(self) -> str:
        return self._model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        payload = self._build_payload(request)
        url = GEMINI_ENDPOINT.format(model=self._model)

        last_error: LLMProviderError | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout, transport=self._transport
                ) as client:
                    response = await client.post(
                        url,
                        json=payload,
                        headers={
                            "x-goog-api-key": self._api_key,
                            "Content-Type": "application/json",
                        },
                    )
            except httpx.TimeoutException as exc:
                last_error = LLMProviderError(
                    f"The language model provider did not answer within "
                    f"{self._timeout:.0f}s."
                )
                logger.warning("gemini request timed out", extra={"attempt": attempt})
                if attempt < MAX_ATTEMPTS:
                    await asyncio.sleep(0.5 * attempt)
                    continue
                raise last_error from exc
            except httpx.HTTPError as exc:
                logger.warning("gemini transport error", extra={"error": str(exc)})
                raise LLMProviderError(
                    "The language model provider could not be reached."
                ) from exc

            if response.status_code == 200:
                return self._parse(response.json(), request)

            body_preview = response.text[:_BODY_PREVIEW_CHARS]
            logger.warning(
                "gemini returned an error",
                extra={
                    "status_code": response.status_code,
                    "attempt": attempt,
                    "body": body_preview,
                },
            )
            if response.status_code in RETRYABLE_STATUS and attempt < MAX_ATTEMPTS:
                await asyncio.sleep(0.5 * attempt)
                continue
            raise LLMProviderError(
                f"The language model provider returned HTTP {response.status_code}."
            )

        raise last_error or LLMProviderError("The language model provider failed.")

    # -- internals ----------------------------------------------------------
    def _build_payload(self, request: LLMRequest) -> dict[str, Any]:
        system_parts = [message.content for message in request.messages if message.role == "system"]
        contents = [
            {
                "role": "model" if message.role == "assistant" else "user",
                "parts": [{"text": message.content}],
            }
            for message in request.messages
            if message.role != "system"
        ]
        if not contents:
            contents = [{"role": "user", "parts": [{"text": ""}]}]

        generation_config: dict[str, Any] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_output_tokens,
            "responseMimeType": (
                "application/json" if request.response_format == "json" else "text/plain"
            ),
        }
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": generation_config,
        }
        if system_parts:
            payload["systemInstruction"] = {
                "parts": [{"text": "\n\n".join(system_parts)}]
            }
        return payload

    def _parse(self, body: Any, request: LLMRequest) -> LLMResponse:
        if not isinstance(body, dict):
            raise LLMProviderError("The provider returned an unexpected response body.")

        blocked = body.get("promptFeedback", {})
        if isinstance(blocked, dict) and blocked.get("blockReason"):
            raise LLMProviderError(
                f"The provider blocked the request ({blocked['blockReason']})."
            )

        candidates = body.get("candidates") or []
        if not candidates:
            raise LLMProviderError("The provider returned no completion candidates.")

        candidate = candidates[0] if isinstance(candidates[0], dict) else {}
        content = candidate.get("content") or {}
        parts = content.get("parts") or []
        text = "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ).strip()

        finish_reason = candidate.get("finishReason")
        if not text:
            raise LLMProviderError(
                f"The provider returned an empty completion (finish reason: {finish_reason})."
            )

        usage_body = body.get("usageMetadata") or {}
        usage = LLMUsage(
            prompt_tokens=_as_int(usage_body.get("promptTokenCount")),
            completion_tokens=_as_int(usage_body.get("candidatesTokenCount")),
            total_tokens=_as_int(usage_body.get("totalTokenCount")),
        )
        logger.info(
            "gemini completion",
            extra={
                "model": self._model,
                "finish_reason": finish_reason,
                "total_tokens": usage.total_tokens,
                "response_format": request.response_format,
            },
        )
        return LLMResponse(
            text=text,
            model=self._model,
            finish_reason=str(finish_reason) if finish_reason else None,
            usage=usage,
        )


def _as_int(value: Any) -> int | None:
    return value if isinstance(value, int) else None


__all__ = ["GEMINI_ENDPOINT", "GeminiProvider", "LLMMessage"]
