"""Vector storage: Qdrant over its REST API, plus an in-process store.

The application talks to Qdrant's HTTP API directly instead of a client library,
for the same reason the LLM provider speaks REST: the surface used here is five
endpoints wide, and keeping it explicit means timeouts, retries and error
translation stay visible and testable with ``httpx.MockTransport``.

``InMemoryVectorStore`` exists for tests and for a deployment with no Qdrant
endpoint: it performs real cosine similarity over real vectors, but its contents
are lost when the process exits, and the API reports it as such.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any, Final, Protocol, runtime_checkable

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.knowledge.embeddings import cosine_similarity
from app.knowledge.errors import VectorStoreError
from app.knowledge.types import VectorMatch, VectorPoint

logger = get_logger(__name__)

RETRYABLE_STATUS: Final[frozenset[int]] = frozenset({429, 500, 502, 503, 504})
MAX_ATTEMPTS: Final = 2
REQUEST_TIMEOUT: Final = 15.0


@runtime_checkable
class VectorStore(Protocol):
    """The vector operations the knowledge service needs."""

    backend: str
    """Backend identifier reported to clients, e.g. ``qdrant``."""

    persistent: bool
    """False for stores whose contents do not survive a restart."""

    async def ensure_ready(self, dimensions: int) -> None:
        """Create the collection/index when it does not exist yet."""
        ...

    async def upsert(self, points: Sequence[VectorPoint]) -> int:
        """Store or replace points; returns the number written."""
        ...

    async def search(
        self,
        vector: Sequence[float],
        *,
        limit: int,
        score_threshold: float,
        document_id: int | None = None,
    ) -> list[VectorMatch]:
        """Return the closest points, highest score first."""
        ...

    async def delete_document(self, document_id: int) -> int:
        """Remove every point belonging to one document."""
        ...

    async def health(self) -> bool:
        """True when the store answers."""
        ...


class QdrantVectorStore:
    """Minimal Qdrant REST client for one collection."""

    backend = "qdrant"
    persistent = True

    def __init__(
        self,
        *,
        url: str,
        collection: str,
        api_key: str | None = None,
        timeout_seconds: float = REQUEST_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base = url.rstrip("/")
        self._collection = collection
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._transport = transport

    @property
    def collection(self) -> str:
        return self._collection

    async def ensure_ready(self, dimensions: int) -> None:
        status, body = await self._request("GET", self._collection_path())
        if status == 404:
            await self._request(
                "PUT",
                self._collection_path(),
                json={
                    "vectors": {"size": dimensions, "distance": "Cosine"},
                },
            )
            logger.info(
                "created qdrant collection",
                extra={"collection": self._collection, "dimensions": dimensions},
            )
            return
        if status != 200:
            raise VectorStoreError(
                f"Qdrant returned HTTP {status} while inspecting the collection."
            )

        existing = _collection_size(body)
        if existing is not None and existing != dimensions:
            raise VectorStoreError(
                "The Qdrant collection was created with "
                f"{existing} dimensions but the configured embedding model produces "
                f"{dimensions}. Use a new QDRANT_COLLECTION or reindex the documents."
            )

    async def upsert(self, points: Sequence[VectorPoint]) -> int:
        if not points:
            return 0
        payload = {
            "points": [
                {"id": point.id, "vector": point.vector, "payload": point.payload}
                for point in points
            ]
        }
        status, body = await self._request(
            "PUT", f"{self._collection_path()}/points?wait=true", json=payload
        )
        if status not in {200, 201}:
            raise VectorStoreError(f"Qdrant returned HTTP {status} while storing points.")
        return len(points)

    async def search(
        self,
        vector: Sequence[float],
        *,
        limit: int,
        score_threshold: float,
        document_id: int | None = None,
    ) -> list[VectorMatch]:
        payload: dict[str, Any] = {
            "query": list(vector),
            "limit": limit,
            "with_payload": True,
            "score_threshold": score_threshold,
        }
        if document_id is not None:
            payload["filter"] = _document_filter(document_id)

        status, body = await self._request(
            "POST", f"{self._collection_path()}/points/query", json=payload
        )
        if status == 404:
            return []
        if status != 200:
            raise VectorStoreError(f"Qdrant returned HTTP {status} while searching.")

        result = body.get("result") if isinstance(body, dict) else None
        raw_points = result.get("points") if isinstance(result, dict) else None
        if not isinstance(raw_points, list):
            return []
        matches: list[VectorMatch] = []
        for item in raw_points:
            if not isinstance(item, dict):
                continue
            item_payload = item.get("payload")
            matches.append(
                VectorMatch(
                    id=str(item.get("id", "")),
                    score=float(item.get("score") or 0.0),
                    payload=item_payload if isinstance(item_payload, dict) else {},
                )
            )
        return matches

    async def delete_document(self, document_id: int) -> int:
        count = await self.count_document_points(document_id)
        status, _ = await self._request(
            "POST",
            f"{self._collection_path()}/points/delete?wait=true",
            json={"filter": _document_filter(document_id)},
        )
        if status not in {200, 404}:
            raise VectorStoreError(f"Qdrant returned HTTP {status} while deleting points.")
        return count

    async def count_document_points(self, document_id: int) -> int:
        status, body = await self._request(
            "POST",
            f"{self._collection_path()}/points/count",
            json={"filter": _document_filter(document_id), "exact": True},
        )
        if status != 200:
            return 0
        result = body.get("result") if isinstance(body, dict) else None
        count = result.get("count") if isinstance(result, dict) else 0
        return int(count or 0)

    async def health(self) -> bool:
        status, _ = await self._request("GET", "/collections")
        return status == 200

    # -- internals ----------------------------------------------------------
    def _collection_path(self) -> str:
        return f"/collections/{self._collection}"

    async def _request(
        self, method: str, path: str, *, json: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["api-key"] = self._api_key

        last_error: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                async with httpx.AsyncClient(
                    base_url=self._base,
                    timeout=self._timeout,
                    transport=self._transport,
                    headers=headers,
                ) as client:
                    response = await client.request(method, path, json=json)
            except httpx.TimeoutException as exc:
                last_error = VectorStoreError("Qdrant did not answer in time.")
                if attempt < MAX_ATTEMPTS:
                    await asyncio.sleep(0.3 * attempt)
                    continue
                raise last_error from exc
            except httpx.HTTPError as exc:
                raise VectorStoreError("Qdrant could not be reached.") from exc

            if response.status_code in RETRYABLE_STATUS and attempt < MAX_ATTEMPTS:
                await asyncio.sleep(0.3 * attempt)
                continue

            body: Any = None
            if response.content:
                try:
                    body = response.json()
                except ValueError:
                    body = None
            if response.status_code >= 500:
                logger.warning(
                    "qdrant server error",
                    extra={"status_code": response.status_code, "path": path},
                )
            return response.status_code, body

        raise last_error or VectorStoreError("Qdrant request failed.")


class InMemoryVectorStore:
    """In-process cosine index used by tests and unconfigured deployments."""

    backend = "memory"
    persistent = False

    def __init__(self) -> None:
        self._points: dict[str, VectorPoint] = {}
        self._dimensions: int | None = None

    async def ensure_ready(self, dimensions: int) -> None:
        if self._dimensions is None:
            self._dimensions = dimensions
        elif self._dimensions != dimensions:
            raise VectorStoreError(
                "The in-memory index holds "
                f"{self._dimensions}-dimension vectors but {dimensions} were requested."
            )

    async def upsert(self, points: Sequence[VectorPoint]) -> int:
        for point in points:
            self._points[point.id] = point
        return len(points)

    async def search(
        self,
        vector: Sequence[float],
        *,
        limit: int,
        score_threshold: float,
        document_id: int | None = None,
    ) -> list[VectorMatch]:
        matches: list[VectorMatch] = []
        for point in self._points.values():
            if document_id is not None and point.payload.get("document_id") != document_id:
                continue
            score = cosine_similarity(vector, point.vector)
            if score >= score_threshold:
                matches.append(VectorMatch(id=point.id, score=score, payload=point.payload))
        matches.sort(key=lambda match: match.score, reverse=True)
        return matches[:limit]

    async def delete_document(self, document_id: int) -> int:
        doomed = [
            point_id
            for point_id, point in self._points.items()
            if point.payload.get("document_id") == document_id
        ]
        for point_id in doomed:
            del self._points[point_id]
        return len(doomed)

    async def health(self) -> bool:
        return True

    def clear(self) -> None:
        self._points.clear()


def _document_filter(document_id: int) -> dict[str, Any]:
    return {"must": [{"key": "document_id", "match": {"value": document_id}}]}


def _collection_size(body: Any) -> int | None:
    try:
        vectors = body["result"]["config"]["params"]["vectors"]
    except (KeyError, TypeError):
        return None
    if isinstance(vectors, dict) and isinstance(vectors.get("size"), int):
        return int(vectors["size"])
    return None


def build_vector_store(settings: Settings) -> VectorStore:
    """Qdrant when configured, otherwise the in-process store.

    The fallback is never silent: service responses and ``/knowledge/config``
    report ``backend: "memory"`` and ``persistent: false``.
    """
    if settings.qdrant_url:
        return QdrantVectorStore(
            url=settings.qdrant_url,
            collection=settings.qdrant_collection,
            api_key=(
                settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
            ),
        )
    return InMemoryVectorStore()
