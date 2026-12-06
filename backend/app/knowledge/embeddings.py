"""Embedding providers.

The rest of the application depends on the ``EmbeddingProvider`` protocol, not
on a vendor: swapping Gemini for a self-hosted model means adding one class and
one branch in ``build_embedding_provider``.

Two backends ship today:

``GeminiEmbeddingProvider``
    Calls the public Generative Language REST API with ``x-goog-api-key`` (the
    key is never placed in a URL, a log line or a response) and batches up to
    100 chunks per request.

``LocalHashEmbeddingProvider``
    Deterministic lexical hashing over word unigrams and bigrams. It needs no
    network or credential, so the pipeline can be exercised end to end in
    development, and the API always reports which backend produced the vectors.
    It is not a semantic model: retrieval is word-overlap based.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Any, Final, Protocol, runtime_checkable

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.knowledge.errors import EmbeddingProviderError

logger = get_logger(__name__)

GEMINI_EMBEDDING_BASE: Final = "https://generativelanguage.googleapis.com/v1beta/models"
BATCH_LIMIT: Final = 100
RETRYABLE_STATUS: Final[frozenset[int]] = frozenset({429, 500, 502, 503, 504})
MAX_ATTEMPTS: Final = 2

_WORD = re.compile(r"[a-z0-9][a-z0-9'\-]*")
_STOPWORDS: Final[frozenset[str]] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "to",
        "was",
        "were",
        "with",
    }
)


@runtime_checkable
class EmbeddingProvider(Protocol):
    """What the knowledge pipeline requires of an embedding backend."""

    name: str
    """Backend identifier reported to clients, e.g. ``gemini``."""

    @property
    def model(self) -> str:
        """Model identifier stored with each document."""
        ...

    @property
    def dimensions(self) -> int:
        """Vector width; the vector store collection must match it."""
        ...

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed chunks for storage."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Embed a question for similarity search."""
        ...


class GeminiEmbeddingProvider:
    """Embed text with Gemini's embedding endpoint."""

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimensions: int,
        timeout_seconds: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("GeminiEmbeddingProvider requires a non-empty API key")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._timeout = timeout_seconds
        self._transport = transport

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed up to ``BATCH_LIMIT`` chunks per request."""
        vectors: list[list[float]] = []
        for offset in range(0, len(texts), BATCH_LIMIT):
            batch = list(texts[offset : offset + BATCH_LIMIT])
            payload = {
                "requests": [
                    {
                        "model": f"models/{self._model}",
                        "content": {"parts": [{"text": text}]},
                        "taskType": "RETRIEVAL_DOCUMENT",
                        "outputDimensionality": self._dimensions,
                    }
                    for text in batch
                ]
            }
            body = await self._post(f"{self._path()}:batchEmbedContents", payload)
            embeddings = body.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                raise EmbeddingProviderError(
                    "The embedding provider returned a different number of vectors than inputs."
                )
            vectors.extend(self._as_vector(item) for item in embeddings)
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        payload = {
            "content": {"parts": [{"text": text}]},
            "taskType": "RETRIEVAL_QUERY",
            "outputDimensionality": self._dimensions,
        }
        body = await self._post(f"{self._path()}:embedContent", payload)
        return self._as_vector(body.get("embedding"))

    # -- internals ----------------------------------------------------------
    def _path(self) -> str:
        return f"{GEMINI_EMBEDDING_BASE}/{self._model}"

    def _as_vector(self, item: Any) -> list[float]:
        values = item.get("values") if isinstance(item, dict) else None
        if not isinstance(values, list) or not values:
            raise EmbeddingProviderError("The embedding provider returned an empty vector.")
        try:
            vector = [float(value) for value in values]
        except (TypeError, ValueError) as exc:
            raise EmbeddingProviderError(
                "The embedding provider returned non-numeric values."
            ) from exc
        if len(vector) != self._dimensions:
            raise EmbeddingProviderError(
                "The embedding provider returned "
                f"{len(vector)} dimensions but {self._dimensions} were requested. "
                "Set EMBEDDING_DIMENSIONS to match the model and reindex."
            )
        return vector

    async def _post(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        last_error: EmbeddingProviderError | None = None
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
                last_error = EmbeddingProviderError(
                    f"The embedding provider did not answer within {self._timeout:.0f}s."
                )
                if attempt < MAX_ATTEMPTS:
                    await asyncio.sleep(0.5 * attempt)
                    continue
                raise last_error from exc
            except httpx.HTTPError as exc:
                raise EmbeddingProviderError(
                    "The embedding provider could not be reached."
                ) from exc

            if response.status_code == 200:
                body = response.json()
                if not isinstance(body, dict):
                    raise EmbeddingProviderError(
                        "The embedding provider returned an unexpected response body."
                    )
                return body

            logger.warning(
                "gemini embedding error",
                extra={"status_code": response.status_code, "attempt": attempt},
            )
            if response.status_code in RETRYABLE_STATUS and attempt < MAX_ATTEMPTS:
                await asyncio.sleep(0.5 * attempt)
                continue
            raise EmbeddingProviderError(
                f"The embedding provider returned HTTP {response.status_code}."
            )

        raise last_error or EmbeddingProviderError("The embedding provider failed.")


class LocalHashEmbeddingProvider:
    """Deterministic lexical embeddings: word unigrams plus bigrams.

    Used when no Gemini credential is configured. Retrieval matches vocabulary,
    not meaning, so the API labels it ``local-hash`` and the UI says so.
    """

    name = "local-hash"

    def __init__(self, *, dimensions: int, model: str = "hash-unigram-bigram-v1") -> None:
        if dimensions < 8:
            raise ValueError("dimensions must be at least 8")
        self._dimensions = dimensions
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        words = [
            _stem(word)
            for word in _WORD.findall(text.lower())
            if word not in _STOPWORDS
        ]
        weights: defaultdict[str, float] = defaultdict(float)
        for word in words:
            weights[f"w:{word}"] += 1.0
        for left, right in zip(words, words[1:], strict=False):
            weights[f"b:{left} {right}"] += 0.6

        vector = [0.0] * self._dimensions
        for token, weight in weights.items():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self._dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            # Sub-linear term frequency keeps repeated words from dominating.
            vector[index] += sign * (1.0 + math.log(weight))

        norm = math.sqrt(sum(value * value for value in vector))
        if norm > 0:
            vector = [value / norm for value in vector]
        return vector


def _stem(word: str) -> str:
    """Crude plural folding, so ``refund`` matches ``refunds``.

    A full stemmer would be a dependency and a behaviour change; the fallback
    backend only needs to stop singular and plural forms missing each other.
    """
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Create the configured embedding backend.

    Gemini is used only when a credential exists; otherwise the deterministic
    lexical backend keeps the pipeline usable and the API reports that choice.
    """
    if settings.embedding_provider_resolved == "gemini" and settings.gemini_api_key:
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    return LocalHashEmbeddingProvider(dimensions=settings.embedding_dimensions)


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    """Cosine similarity, used by the in-process store."""
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)
