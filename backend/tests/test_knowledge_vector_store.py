"""Vector store behaviour.

``QdrantVectorStore`` is tested against ``httpx.MockTransport``: the real request
shapes (collection creation, point upsert, query, count, delete) are asserted, so
a change to the Qdrant API surface this app relies on fails here.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.knowledge.errors import VectorStoreError
from app.knowledge.types import VectorPoint
from app.knowledge.vector_store import InMemoryVectorStore, QdrantVectorStore

COLLECTION = "insightflow_documents"
DIMENSIONS = 4


def point(number: int, vector: list[float], document_id: int = 1) -> VectorPoint:
    return VectorPoint(
        id=f"00000000-0000-0000-0000-00000000000{number}",
        vector=vector,
        payload={
            "document_id": document_id,
            "document_name": "handbook.pdf",
            "page_number": number,
            "chunk_index": number,
            "text": f"chunk {number}",
        },
    )


def qdrant(handler) -> QdrantVectorStore:
    return QdrantVectorStore(
        url="http://qdrant.test",
        collection=COLLECTION,
        transport=httpx.MockTransport(handler),
    )


def collection_body(size: int = DIMENSIONS) -> dict[str, object]:
    return {"result": {"config": {"params": {"vectors": {"size": size, "distance": "Cosine"}}}}}


# --- qdrant ----------------------------------------------------------------
async def test_collection_is_created_with_the_embedding_dimensions() -> None:
    calls: list[tuple[str, str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        calls.append((request.method, request.url.path, body))
        if request.method == "GET":
            return httpx.Response(404, json={"status": {"error": "not found"}})
        return httpx.Response(200, json={"result": True, "status": "ok"})

    await qdrant(handler).ensure_ready(DIMENSIONS)

    assert [(method, path) for method, path, _ in calls] == [
        ("GET", f"/collections/{COLLECTION}"),
        ("PUT", f"/collections/{COLLECTION}"),
    ]
    created = calls[1][2]["vectors"]
    assert created == {"size": DIMENSIONS, "distance": "Cosine"}


async def test_existing_collection_is_not_recreated() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        return httpx.Response(200, json=collection_body())

    await qdrant(handler).ensure_ready(DIMENSIONS)
    assert calls == ["GET"]


async def test_dimension_change_is_reported_with_recovery_advice() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=collection_body(size=768))

    with pytest.raises(VectorStoreError) as error:
        await qdrant(handler).ensure_ready(384)
    assert "reindex" in str(error.value)


async def test_upsert_sends_vectors_and_payloads() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["query"] = request.url.query.decode()
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"result": {"operation_id": 1}, "status": "ok"})

    written = await qdrant(handler).upsert([point(1, [0.1, 0.2, 0.3, 0.4])])

    assert written == 1
    assert str(captured["path"]).endswith("/points")
    assert "wait=true" in str(captured["query"])
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["points"][0]["vector"] == [0.1, 0.2, 0.3, 0.4]
    assert body["points"][0]["payload"]["document_name"] == "handbook.pdf"


async def test_search_parses_points_and_sends_the_threshold() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "result": {
                    "points": [
                        {
                            "id": "a",
                            "score": 0.87,
                            "payload": {
                                "document_id": 4,
                                "document_name": "handbook.pdf",
                                "page_number": 2,
                                "chunk_index": 1,
                                "text": "warranty text",
                            },
                        }
                    ]
                },
                "status": "ok",
            },
        )

    matches = await qdrant(handler).search(
        [0.1, 0.2, 0.3, 0.4], limit=5, score_threshold=0.25
    )

    assert str(captured["path"]).endswith("/points/query")
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["limit"] == 5
    assert body["score_threshold"] == 0.25
    assert body["with_payload"] is True
    assert len(matches) == 1
    assert matches[0].score == 0.87
    assert matches[0].payload["page_number"] == 2


async def test_search_can_be_scoped_to_one_document() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"result": {"points": []}})

    await qdrant(handler).search(
        [0.1, 0.2, 0.3, 0.4], limit=3, score_threshold=0.0, document_id=42
    )

    body = captured["body"]
    assert isinstance(body, dict)
    assert body["filter"] == {"must": [{"key": "document_id", "match": {"value": 42}}]}


async def test_missing_collection_search_returns_no_matches() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"status": {"error": "not found"}})

    assert await qdrant(handler).search([0.1], limit=3, score_threshold=0.0) == []


async def test_delete_counts_then_removes_the_documents_points() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.url.path.endswith("/points/count"):
            return httpx.Response(200, json={"result": {"count": 3}})
        return httpx.Response(200, json={"result": {"operation_id": 2}})

    deleted = await qdrant(handler).delete_document(7)

    assert deleted == 3
    assert calls[0][1].endswith("/points/count")
    assert calls[1][1].endswith("/points/delete")


async def test_server_error_becomes_a_vector_store_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"status": {"error": "boom"}})

    with pytest.raises(VectorStoreError):
        await qdrant(handler).search([0.1], limit=3, score_threshold=0.0)


async def test_unreachable_host_becomes_a_vector_store_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(VectorStoreError):
        await qdrant(handler).ensure_ready(DIMENSIONS)


async def test_health_reports_whether_qdrant_answers() -> None:
    def healthy(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"result": {"collections": []}})

    def broken(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"status": {"error": "unavailable"}})

    assert await qdrant(healthy).health() is True
    assert await qdrant(broken).health() is False


# --- in-memory -------------------------------------------------------------
async def test_memory_store_orders_results_by_similarity() -> None:
    store = InMemoryVectorStore()
    await store.ensure_ready(DIMENSIONS)
    await store.upsert(
        [
            point(1, [1.0, 0.0, 0.0, 0.0]),
            point(2, [0.0, 1.0, 0.0, 0.0]),
        ]
    )

    matches = await store.search([1.0, 0.1, 0.0, 0.0], limit=2, score_threshold=0.0)
    assert matches[0].payload["chunk_index"] == 1
    assert matches[0].score > matches[1].score


async def test_memory_store_applies_the_threshold() -> None:
    store = InMemoryVectorStore()
    await store.ensure_ready(DIMENSIONS)
    await store.upsert([point(1, [1.0, 0.0, 0.0, 0.0])])

    assert await store.search([0.0, 1.0, 0.0, 0.0], limit=5, score_threshold=0.3) == []


async def test_memory_store_deletes_only_one_documents_points() -> None:
    store = InMemoryVectorStore()
    await store.ensure_ready(DIMENSIONS)
    await store.upsert([point(1, [1.0, 0.0, 0.0, 0.0], 1), point(2, [0.0, 1.0, 0.0, 0.0], 2)])

    assert await store.delete_document(1) == 1
    remaining = await store.search([0.0, 1.0, 0.0, 0.0], limit=5, score_threshold=0.0)
    assert [match.payload["document_id"] for match in remaining] == [2]


async def test_memory_store_rejects_a_dimension_change() -> None:
    store = InMemoryVectorStore()
    await store.ensure_ready(4)
    with pytest.raises(VectorStoreError):
        await store.ensure_ready(8)
