"""Integration tests against a running Qdrant instance.

Skipped unless ``TEST_QDRANT_URL`` is set (for example
``TEST_QDRANT_URL=http://127.0.0.1:6333``). Each test uses its own collection and
deletes it afterwards, so a developer's existing collections are untouched.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_optional_llm_provider
from app.core.config import Environment, Settings
from app.knowledge.types import VectorPoint
from app.knowledge.vector_store import QdrantVectorStore
from app.main import create_app
from tests.documents import build_pdf
from tests.fakes import ScriptedProvider

QDRANT_URL = os.environ.get("TEST_QDRANT_URL", "").strip()
pytestmark = pytest.mark.skipif(
    not QDRANT_URL, reason="set TEST_QDRANT_URL to run Qdrant integration tests"
)


def unique_collection() -> str:
    return f"insightflow_test_{uuid.uuid4().hex[:12]}"


@asynccontextmanager
async def store_for(collection: str, dimensions: int = 8) -> AsyncIterator[QdrantVectorStore]:
    store = QdrantVectorStore(url=QDRANT_URL, collection=collection)
    await store.ensure_ready(dimensions)
    try:
        yield store
    finally:
        async with httpx.AsyncClient(base_url=QDRANT_URL, timeout=10) as client:
            await client.delete(f"/collections/{collection}")


@contextmanager
def api_client_for(
    seeded_database: str, provider: ScriptedProvider, collection: str
) -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        environment=Environment.test,
        database_url=seeded_database,
        gemini_api_key=None,
        qdrant_url=QDRANT_URL,
        qdrant_collection=collection,
        knowledge_score_threshold=0.05,
        log_level="WARNING",
    )
    app = create_app(settings)
    app.dependency_overrides[get_optional_llm_provider] = lambda: provider
    with TestClient(app) as client:
        yield client


@pytest.mark.asyncio
async def test_real_qdrant_stores_searches_and_deletes_points() -> None:
    collection = unique_collection()
    async with store_for(collection) as store:
        assert await store.health() is True
        written = await store.upsert(
            [
                VectorPoint(
                    id=str(uuid.uuid4()),
                    vector=[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                    payload={
                        "document_id": 1,
                        "document_name": "alpha.txt",
                        "chunk_index": 0,
                        "text": "alpha content",
                    },
                ),
                VectorPoint(
                    id=str(uuid.uuid4()),
                    vector=[0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                    payload={
                        "document_id": 2,
                        "document_name": "beta.txt",
                        "chunk_index": 0,
                        "text": "beta content",
                    },
                ),
            ]
        )
        assert written == 2

        matches = await store.search(
            [1.0, 0.05, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], limit=2, score_threshold=0.0
        )
        assert len(matches) == 2
        assert matches[0].payload["document_name"] == "alpha.txt"
        assert matches[0].score > matches[1].score

        assert await store.count_document_points(1) == 1
        assert await store.delete_document(1) == 1
        # Qdrant excludes points scoring exactly 0, so query with beta's vector.
        remaining = await store.search(
            [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], limit=5, score_threshold=0.0
        )
        assert [match.payload["document_id"] for match in remaining] == [2]


@pytest.mark.asyncio
async def test_collection_is_reused_without_duplicating_vectors() -> None:
    collection = unique_collection()
    async with store_for(collection) as store:
        point = VectorPoint(
            id=str(uuid.uuid4()),
            vector=[0.5] * 8,
            payload={
                "document_id": 3,
                "document_name": "gamma.txt",
                "chunk_index": 0,
                "text": "gamma",
            },
        )
        await store.upsert([point])
        await store.upsert([point])
        assert await store.count_document_points(3) == 1


def test_upload_and_ask_round_trip_through_qdrant(seeded_database: str) -> None:
    """The full pipeline: real Qdrant, real parser, scripted model."""
    collection = unique_collection()
    provider = ScriptedProvider(
        {
            "answer_question": [
                {
                    "answer": "The warranty period is 24 months [1].",
                    "citations": [1],
                    "grounded": True,
                }
            ]
        }
    )
    pdf = build_pdf(
        [
            "Hardware handbook introduction page.",
            "The warranty period for hardware is 24 months from delivery.",
        ]
    )
    try:
        with api_client_for(seeded_database, provider, collection) as client:
            uploaded = client.post(
                "/api/v1/knowledge/upload",
                files={"file": ("handbook.pdf", pdf, "application/pdf")},
            )
            assert uploaded.status_code == 201, uploaded.text
            assert uploaded.json()["status"] == "ready"

            answer = client.post(
                "/api/v1/knowledge/ask",
                json={"question": "What is the warranty period for hardware?"},
            )
            assert answer.status_code == 200, answer.text
            body = answer.json()

            assert body["vector_backend"] == "qdrant"
            assert body["status"] == "answered"
            assert body["citations"][0]["document_name"] == "handbook.pdf"
            assert body["citations"][0]["page_number"] == 2

            deleted = client.delete(
                f"/api/v1/knowledge/documents/{uploaded.json()['id']}"
            )
            assert deleted.status_code == 200
            assert deleted.json()["vectors_deleted"] >= 1
    finally:
        httpx.delete(f"{QDRANT_URL}/collections/{collection}", timeout=10)
