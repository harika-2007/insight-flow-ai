"""Query embedding and similarity search.

The vector payload is treated as untrusted input: Qdrant returns whatever was
stored, so every field is type-checked before it becomes a citation. Hits that
cannot be described (no document id or no text) are dropped rather than shown
with a blank source.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.core.logging import get_logger
from app.knowledge.embeddings import EmbeddingProvider
from app.knowledge.types import RetrievedChunk
from app.knowledge.vector_store import VectorStore

logger = get_logger(__name__)

MAX_EXCERPT_CHARS = 2000


@dataclass(frozen=True, slots=True)
class RetrievalOutcome:
    """Retrieved chunks plus what the search actually cost."""

    chunks: list[RetrievedChunk] = field(default_factory=list)
    query_dimensions: int = 0
    embed_duration_ms: float = 0.0
    search_duration_ms: float = 0.0
    top_score: float | None = None

    @property
    def is_empty(self) -> bool:
        return not self.chunks


class KnowledgeRetriever:
    """Embed a question and fetch the closest stored chunks."""

    def __init__(
        self,
        *,
        embeddings: EmbeddingProvider,
        vector_store: VectorStore,
        score_threshold: float,
    ) -> None:
        self._embeddings = embeddings
        self._store = vector_store
        self._threshold = score_threshold

    async def search(self, question: str, *, top_k: int) -> RetrievalOutcome:
        started = time.perf_counter()
        vector = await self._embeddings.embed_query(question)
        embed_ms = (time.perf_counter() - started) * 1000

        started = time.perf_counter()
        matches = await self._store.search(
            vector,
            limit=max(1, top_k),
            score_threshold=self._threshold,
        )
        search_ms = (time.perf_counter() - started) * 1000

        chunks = resolve_matches(matches)
        logger.info(
            "knowledge retrieval",
            extra={
                "matches": len(matches),
                "chunks": len(chunks),
                "top_score": chunks[0].score if chunks else None,
            },
        )
        return RetrievalOutcome(
            chunks=chunks,
            query_dimensions=len(vector),
            embed_duration_ms=round(embed_ms, 2),
            search_duration_ms=round(search_ms, 2),
            top_score=chunks[0].score if chunks else None,
        )


def resolve_matches(matches: Sequence[object]) -> list[RetrievedChunk]:
    """Turn vector hits into citable chunks, dropping malformed payloads."""
    # Keyed by (document, chunk) so a point returned twice keeps its best score.
    resolved: dict[tuple[int, int], RetrievedChunk] = {}

    for match in matches:
        payload = getattr(match, "payload", None)
        score = getattr(match, "score", None)
        if not isinstance(payload, dict) or not isinstance(score, (int, float)):
            continue

        document_id = payload.get("document_id")
        document_name = payload.get("document_name")
        chunk_index = payload.get("chunk_index")
        text = payload.get("text")
        if not isinstance(document_id, int) or not isinstance(chunk_index, int):
            continue
        if not isinstance(document_name, str) or not isinstance(text, str):
            continue
        if not text.strip():
            continue

        key = (document_id, chunk_index)
        candidate = RetrievedChunk(
            document_id=document_id,
            document_name=document_name,
            page_number=(
                payload.get("page_number")
                if isinstance(payload.get("page_number"), int)
                else None
            ),
            chunk_index=chunk_index,
            text=text[:MAX_EXCERPT_CHARS],
            score=round(float(score), 4),
        )
        existing = resolved.get(key)
        if existing is None or candidate.score > existing.score:
            resolved[key] = candidate

    return sorted(resolved.values(), key=lambda chunk: chunk.score, reverse=True)
