"""Contract tests for the Gemini provider.

The provider is exercised through ``httpx.MockTransport``: the real request
shaping, retry and error mapping code runs, but no network call is made and no
credential is required. This is not a live provider test — it verifies the
wire format this application depends on.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

from app.ai.gemini import GEMINI_ENDPOINT, GeminiProvider
from app.ai.provider import LLMMessage, LLMRequest
from app.core.errors import LLMProviderError

SUCCESS_BODY = {
    "candidates": [
        {
            "content": {"parts": [{"text": '{"intent": "data_question"}'}]},
            "finishReason": "STOP",
        }
    ],
    "usageMetadata": {
        "promptTokenCount": 120,
        "candidatesTokenCount": 12,
        "totalTokenCount": 132,
    },
}


def provider_with(handler: Callable[[httpx.Request], httpx.Response]) -> GeminiProvider:
    return GeminiProvider(
        api_key="test-key-not-a-secret",
        model="gemini-test",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )


def request_json() -> LLMRequest:
    return LLMRequest(
        messages=[
            LLMMessage("system", "You are a SQL analyst."),
            LLMMessage("user", "How many orders per status?"),
        ],
        temperature=0.2,
        response_format="json",
        max_output_tokens=256,
    )


async def test_request_shape_and_parsed_response() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["key"] = request.headers.get("x-goog-api-key")
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json=SUCCESS_BODY)

    provider = provider_with(handler)
    assert provider.name == "gemini"
    assert provider.model == "gemini-test"

    response = await provider.generate(request_json())

    assert captured["url"] == GEMINI_ENDPOINT.format(model="gemini-test")
    # The key travels in a header, never in the URL or the body.
    assert captured["key"] == "test-key-not-a-secret"
    assert "test-key-not-a-secret" not in str(captured["url"])

    body = captured["body"]
    assert isinstance(body, dict)
    assert body["systemInstruction"] == {"parts": [{"text": "You are a SQL analyst."}]}
    assert body["contents"] == [
        {"role": "user", "parts": [{"text": "How many orders per status?"}]}
    ]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["generationConfig"]["maxOutputTokens"] == 256
    assert body["generationConfig"]["temperature"] == 0.2

    assert response.text == '{"intent": "data_question"}'
    assert response.finish_reason == "STOP"
    assert response.usage.prompt_tokens == 120
    assert response.usage.completion_tokens == 12
    assert response.usage.total_tokens == 132


async def test_client_error_is_mapped_to_provider_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "API key not valid"}})

    with pytest.raises(LLMProviderError) as error:
        await provider_with(handler).generate(request_json())
    assert "HTTP 400" in str(error.value)
    assert "API key not valid" not in str(error.value)


async def test_transient_status_is_retried_once() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, json={"error": {"message": "rate limited"}})
        return httpx.Response(200, json=SUCCESS_BODY)

    response = await provider_with(handler).generate(request_json())
    assert len(calls) == 2
    assert response.finish_reason == "STOP"


async def test_persistent_failure_is_not_retried_forever() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503, json={"error": {"message": "unavailable"}})

    with pytest.raises(LLMProviderError):
        await provider_with(handler).generate(request_json())
    assert len(calls) == 2


async def test_timeout_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(LLMProviderError) as error:
        await provider_with(handler).generate(request_json())
    assert "did not answer" in str(error.value)


async def test_blocked_or_empty_completion_is_an_error() -> None:
    def blocked(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"promptFeedback": {"blockReason": "SAFETY"}, "candidates": []}
        )

    def empty(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"candidates": [{"content": {"parts": []}}]})

    with pytest.raises(LLMProviderError) as blocked_error:
        await provider_with(blocked).generate(request_json())
    assert "SAFETY" in str(blocked_error.value)

    with pytest.raises(LLMProviderError):
        await provider_with(empty).generate(request_json())


def test_provider_requires_a_key() -> None:
    with pytest.raises(ValueError):
        GeminiProvider(api_key="   ", model="gemini-test")
