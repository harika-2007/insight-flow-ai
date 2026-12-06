"""Embedding backends.

The Gemini backend is exercised through ``httpx.MockTransport``: request shaping,
task types, batching, dimension checks and error mapping all run for real, but no
network call is made. The local backend is deterministic and is checked for the
properties retrieval depends on.
"""

from __future__ import annotations

import json
import math

import httpx
import pytest

from app.core.config import Environment, Settings
from app.knowledge.embeddings import (
    GeminiEmbeddingProvider,
    LocalHashEmbeddingProvider,
    build_embedding_provider,
    cosine_similarity,
)
from app.knowledge.errors import EmbeddingProviderError

DIMENSIONS = 32


def local() -> LocalHashEmbeddingProvider:
    return LocalHashEmbeddingProvider(dimensions=DIMENSIONS)


# --- local backend ---------------------------------------------------------
async def test_local_embeddings_are_deterministic_and_normalised() -> None:
    first = await local().embed_query("Warranty covers hardware for 24 months")
    second = await local().embed_query("Warranty covers hardware for 24 months")

    assert first == second
    assert len(first) == DIMENSIONS
    assert math.isclose(math.sqrt(sum(value * value for value in first)), 1.0, rel_tol=1e-6)


async def test_local_embeddings_rank_shared_vocabulary_higher() -> None:
    provider = local()
    question = await provider.embed_query("express shipping delivery time")
    related = await provider.embed_query("Express shipping takes two days for delivery")
    unrelated = await provider.embed_query("Quarterly revenue per customer segment")

    assert cosine_similarity(question, related) > cosine_similarity(question, unrelated)


async def test_empty_text_produces_a_zero_vector_without_crashing() -> None:
    vector = await local().embed_query("   ")
    assert len(vector) == DIMENSIONS
    assert all(value == 0.0 for value in vector)


def test_local_backend_ignores_stopwords() -> None:
    provider = local()
    with_stopwords = provider._vector("the warranty of the hardware")
    without = provider._vector("warranty hardware")
    assert with_stopwords == without


# --- provider selection ----------------------------------------------------
def test_missing_credential_selects_the_local_backend() -> None:
    settings = Settings(
        _env_file=None, environment=Environment.test, gemini_api_key=None
    )
    provider = build_embedding_provider(settings)
    assert provider.name == "local-hash"
    assert settings.embedding_provider_resolved == "local-hash"


def test_credential_selects_gemini() -> None:
    settings = Settings(
        _env_file=None,
        environment=Environment.test,
        gemini_api_key="test-key",
        embedding_model="gemini-embedding-001",
        embedding_dimensions=64,
    )
    provider = build_embedding_provider(settings)
    assert provider.name == "gemini"
    assert provider.model == "gemini-embedding-001"
    assert provider.dimensions == 64


# --- gemini wire format ----------------------------------------------------
def gemini(handler) -> GeminiEmbeddingProvider:
    return GeminiEmbeddingProvider(
        api_key="test-key-not-a-secret",
        model="gemini-embedding-001",
        dimensions=DIMENSIONS,
        transport=httpx.MockTransport(handler),
    )


async def test_document_embeddings_use_the_batch_endpoint() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        body = json.loads(request.content)
        return httpx.Response(
            200, json={"embeddings": [{"values": [0.1] * DIMENSIONS} for _ in body["requests"]]}
        )

    vectors = await gemini(handler).embed_documents(["first chunk", "second chunk"])

    assert len(vectors) == 2
    assert len(vectors[0]) == DIMENSIONS
    request = captured[0]
    assert request.url.path.endswith(":batchEmbedContents")
    assert "test-key-not-a-secret" not in str(request.url)
    assert request.headers["x-goog-api-key"] == "test-key-not-a-secret"
    body = json.loads(request.content)
    assert [item["taskType"] for item in body["requests"]] == [
        "RETRIEVAL_DOCUMENT",
        "RETRIEVAL_DOCUMENT",
    ]
    assert body["requests"][0]["outputDimensionality"] == DIMENSIONS
    assert body["requests"][1]["content"]["parts"][0]["text"] == "second chunk"


async def test_query_embeddings_are_tagged_as_retrieval_queries() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"embedding": {"values": [0.2] * DIMENSIONS}})

    vector = await gemini(handler).embed_query("How long is the warranty?")

    assert len(vector) == DIMENSIONS
    assert str(captured["path"]).endswith(":embedContent")
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["taskType"] == "RETRIEVAL_QUERY"


async def test_wrong_dimension_count_is_reported_clearly() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embedding": {"values": [0.1, 0.2, 0.3]}})

    with pytest.raises(EmbeddingProviderError) as error:
        await gemini(handler).embed_query("question")
    assert "EMBEDDING_DIMENSIONS" in str(error.value)


async def test_vector_count_mismatch_is_an_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embeddings": [{"values": [0.1] * DIMENSIONS}]})

    with pytest.raises(EmbeddingProviderError):
        await gemini(handler).embed_documents(["one", "two"])


async def test_provider_http_error_is_mapped() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "invalid key"}})

    with pytest.raises(EmbeddingProviderError) as error:
        await gemini(handler).embed_query("question")
    assert "HTTP 400" in str(error.value)
    assert "invalid key" not in str(error.value)


async def test_transient_error_is_retried_once() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503, json={"error": {"message": "unavailable"}})
        return httpx.Response(200, json={"embedding": {"values": [0.1] * DIMENSIONS}})

    await gemini(handler).embed_query("question")
    assert len(calls) == 2
