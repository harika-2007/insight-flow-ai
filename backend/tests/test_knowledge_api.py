"""End-to-end tests for ``/api/v1/knowledge``.

The real app, the real seeded PostgreSQL database, the real parsers and the
in-process vector store run for every test; only the language model and (in the
failure test) the embedding provider are replaced. That means ingestion, chunk
storage, similarity search, citation building and history are all exercised.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.ai.provider import LLMProvider
from app.api.deps import get_embedding_provider, get_optional_llm_provider
from app.core.config import Environment, Settings
from app.knowledge.errors import EmbeddingProviderError
from app.main import create_app
from tests.documents import build_docx, build_pdf
from tests.fakes import ScriptedProvider

SHIPPING = (
    b"Shipping guide\n\n"
    b"Standard shipping takes five business days.\n"
    b"Express shipping takes two business days and costs 15 USD.\n"
)
REFUNDS = (
    b"Refund policy\n\n"
    b"Refunds are accepted within 30 days of delivery.\n"
    b"Refunds above 500 USD need manager approval.\n"
)
WARRANTY_PDF = build_pdf(
    [
        "NovaMart hardware handbook. This page covers the introduction.",
        "The warranty period for hardware is 24 months from delivery.",
    ]
)
ESCALATION = build_docx(
    [
        "Support escalation policy",
        "Tier two tickets are answered within four business hours.",
    ]
)


@contextmanager
def knowledge_client(
    seeded_database: str,
    provider: LLMProvider | None = None,
    *,
    embeddings: object | None = None,
    **overrides: object,
) -> Iterator[TestClient]:
    values: dict[str, object] = {
        "environment": Environment.test,
        "database_url": seeded_database,
        "gemini_api_key": None,
        "log_level": "WARNING",
        "knowledge_score_threshold": 0.05,
    }
    values.update(overrides)
    settings = Settings(_env_file=None, **values)  # type: ignore[arg-type]
    app = create_app(settings)
    if provider is not None:
        app.dependency_overrides[get_optional_llm_provider] = lambda: provider
    if embeddings is not None:
        app.dependency_overrides[get_embedding_provider] = lambda: embeddings
    with TestClient(app) as client:
        yield client


def upload(
    client: TestClient,
    content: bytes,
    filename: str,
    content_type: str = "text/plain",
):
    return client.post(
        "/api/v1/knowledge/upload",
        files={"file": (filename, content, content_type)},
    )


def ask(client: TestClient, question: str):
    return client.post("/api/v1/knowledge/ask", json={"question": question})


# --- upload and listing ----------------------------------------------------
def test_txt_upload_is_chunked_embedded_and_listed(api_client: TestClient) -> None:
    response = upload(api_client, SHIPPING, "shipping.txt")
    assert response.status_code == 201, response.text

    document = response.json()
    assert document["filename"] == "shipping.txt"
    assert document["content_type"] == "text/plain"
    assert document["status"] == "ready"
    assert document["chunk_count"] >= 1
    assert document["page_count"] == 1
    assert document["char_count"] > 0
    assert document["embedding_provider"] == "local-hash"
    assert document["error_code"] is None
    assert len(document["checksum"]) == 64

    listing = api_client.get("/api/v1/knowledge/documents").json()
    assert listing["total"] == 1
    assert listing["ready_count"] == 1
    assert listing["items"][0]["id"] == document["id"]


def test_pdf_and_docx_are_indexed_with_their_metadata(api_client: TestClient) -> None:
    pdf = upload(api_client, WARRANTY_PDF, "handbook.pdf", "application/pdf").json()
    docx = upload(
        api_client,
        ESCALATION,
        "policy.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ).json()

    assert pdf["page_count"] == 2
    assert pdf["content_type"] == "application/pdf"
    assert docx["page_count"] == 1
    assert docx["status"] == "ready"


def test_duplicate_upload_is_rejected_with_the_existing_id(api_client: TestClient) -> None:
    first = upload(api_client, SHIPPING, "shipping.txt").json()
    duplicate = upload(api_client, SHIPPING, "shipping-copy.txt")

    assert duplicate.status_code == 409
    error = duplicate.json()["error"]
    assert error["code"] == "duplicate_document"
    assert error["details"]["document_id"] == first["id"]
    assert api_client.get("/api/v1/knowledge/documents").json()["total"] == 1


def test_unsupported_file_type_is_rejected(api_client: TestClient) -> None:
    response = upload(api_client, b"malware", "payload.exe", "application/octet-stream")
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_file_type"

    disguised = upload(api_client, b"not a pdf", "fake.pdf", "application/pdf")
    assert disguised.status_code == 415


def test_oversized_upload_is_rejected_without_being_stored(seeded_database: str) -> None:
    with knowledge_client(seeded_database, knowledge_max_upload_bytes=1024) as client:
        response = upload(client, b"x" * 4096, "big.txt")
        assert response.status_code == 413
        assert response.json()["error"]["code"] == "file_too_large"
        assert client.get("/api/v1/knowledge/documents").json()["total"] == 0


def test_empty_document_is_rejected(api_client: TestClient) -> None:
    response = upload(api_client, b"   \n\n\t\n", "blank.txt")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "empty_document"
    assert api_client.get("/api/v1/knowledge/documents").json()["total"] == 0


def test_document_list_limit_is_bounded(api_client: TestClient) -> None:
    assert api_client.get("/api/v1/knowledge/documents", params={"limit": 0}).status_code == 422
    assert api_client.get("/api/v1/knowledge/documents", params={"limit": 101}).status_code == 422


# --- answering -------------------------------------------------------------
def test_ask_returns_a_grounded_answer_with_a_real_citation(
    seeded_database: str,
) -> None:
    provider = ScriptedProvider(
        {
            "answer_question": [
                {
                    "answer": "Express shipping takes two business days [1].",
                    "citations": [1],
                    "grounded": True,
                }
            ]
        }
    )
    with knowledge_client(seeded_database, provider) as client:
        upload(client, SHIPPING, "shipping.txt")
        response = ask(client, "How long does express shipping take?")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "answered"
    assert body["grounded"] is True
    assert body["source_count"] >= 1
    assert body["top_score"] > 0

    citation = body["citations"][0]
    assert citation["number"] == 1
    assert citation["document_name"] == "shipping.txt"
    assert citation["page_number"] is None
    assert "Express shipping" in citation["excerpt"]
    assert citation["score"] > 0

    assert body["embedding_provider"] == "local-hash"
    assert body["vector_backend"] == "memory"
    assert body["model"] == "scripted-model"
    assert body["retrieval_duration_ms"] >= 0
    assert body["generation_duration_ms"] >= 0
    assert [step["node"] for step in body["trace"]] == [
        "embed_question",
        "retrieve_chunks",
        "generate_answer",
    ]


def test_citations_point_at_the_document_that_answers_the_question(
    seeded_database: str,
) -> None:
    """Retrieval must pick the refund policy, not the shipping guide."""
    provider = ScriptedProvider(
        {
            "answer_question": [
                {
                    "answer": "Refunds are accepted within 30 days [1].",
                    "citations": [1],
                    "grounded": True,
                }
            ]
        }
    )
    with knowledge_client(seeded_database, provider) as client:
        upload(client, SHIPPING, "shipping.txt")
        upload(client, REFUNDS, "refunds.txt")
        body = ask(client, "How many days do I have to request a refund?").json()

    assert body["status"] == "answered"
    names = {citation["document_name"] for citation in body["citations"]}
    assert names == {"refunds.txt"}
    assert "30 days" in body["citations"][0]["excerpt"]


def test_pdf_citations_carry_the_page_number(seeded_database: str) -> None:
    provider = ScriptedProvider(
        {
            "answer_question": [
                {
                    "answer": "The hardware warranty is 24 months [1].",
                    "citations": [1],
                    "grounded": True,
                }
            ]
        }
    )
    with knowledge_client(seeded_database, provider) as client:
        upload(client, WARRANTY_PDF, "handbook.pdf", "application/pdf")
        body = ask(client, "What is the warranty period for hardware?").json()

    citation = body["citations"][0]
    assert citation["document_name"] == "handbook.pdf"
    assert citation["page_number"] == 2
    assert "24 months" in citation["excerpt"]


def test_a_fabricated_citation_number_is_discarded(seeded_database: str) -> None:
    provider = ScriptedProvider(
        {
            "answer_question": [
                {
                    "answer": "The warranty is 36 months [9].",
                    "citations": [9],
                    "grounded": True,
                }
            ]
        }
    )
    with knowledge_client(seeded_database, provider) as client:
        upload(client, SHIPPING, "shipping.txt")
        body = ask(client, "How long does shipping take?").json()

    assert body["status"] == "insufficient_sources"
    assert body["grounded"] is False
    assert body["citations"] == []


def test_a_model_that_declines_grounding_produces_no_citations(
    seeded_database: str,
) -> None:
    provider = ScriptedProvider(
        {
            "answer_question": [
                {
                    "answer": "The uploaded documents do not cover shipping costs to Europe.",
                    "citations": [1],
                    "grounded": False,
                }
            ]
        }
    )
    with knowledge_client(seeded_database, provider) as client:
        upload(client, SHIPPING, "shipping.txt")
        # The question matches the shipping document, so retrieval succeeds and
        # the model is asked; it is the model that declines to ground the answer.
        body = ask(client, "What are the shipping costs to Europe?").json()

    assert body["source_count"] >= 1
    assert body["status"] == "insufficient_sources"
    assert body["grounded"] is False
    assert body["citations"] == []
    assert "Europe" in body["answer"]


def test_no_matching_chunks_skips_generation_entirely(seeded_database: str) -> None:
    provider = ScriptedProvider()
    with knowledge_client(
        seeded_database, provider, knowledge_score_threshold=0.99
    ) as client:
        upload(client, SHIPPING, "shipping.txt")
        body = ask(client, "What is the capital of France?").json()

    assert body["status"] == "no_sources"
    assert body["grounded"] is False
    assert body["citations"] == []
    assert body["model"] is None
    # The model was never asked, so it cannot hallucinate an answer.
    assert provider.calls == []


def test_ask_without_a_provider_credential_returns_503(api_client: TestClient) -> None:
    upload(api_client, SHIPPING, "shipping.txt")
    response = ask(api_client, "How long does express shipping take?")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_not_configured"
    # Upload works without a generation credential.
    assert api_client.get("/api/v1/knowledge/documents").json()["ready_count"] == 1


def test_ask_validates_the_question(seeded_database: str) -> None:
    with knowledge_client(seeded_database, ScriptedProvider()) as client:
        assert ask(client, "hi").status_code == 422
        assert client.post(
            "/api/v1/knowledge/ask", json={"question": "valid question", "top_k": 0}
        ).status_code == 422


# --- failures, deletion and history ---------------------------------------
class FailingEmbeddings:
    """Embedding backend that fails, to prove the document is marked failed."""

    name = "failing"
    model = "failing-v1"
    dimensions = 16

    async def embed_documents(self, texts: object) -> list[list[float]]:
        raise EmbeddingProviderError("The embedding provider is unavailable.")

    async def embed_query(self, text: str) -> list[float]:
        raise EmbeddingProviderError("The embedding provider is unavailable.")


def test_embedding_failure_leaves_a_visible_failed_document(
    seeded_database: str,
) -> None:
    with knowledge_client(seeded_database, embeddings=FailingEmbeddings()) as client:
        response = upload(client, SHIPPING, "shipping.txt")
        assert response.status_code == 502
        assert response.json()["error"]["code"] == "embedding_provider_error"

        listing = client.get("/api/v1/knowledge/documents").json()

    assert listing["total"] == 1
    assert listing["ready_count"] == 0
    failed = listing["items"][0]
    assert failed["status"] == "failed"
    assert failed["error_code"] == "embedding_provider_error"
    assert failed["chunk_count"] == 0


def test_delete_removes_the_document_and_its_vectors(seeded_database: str) -> None:
    provider = ScriptedProvider()
    with knowledge_client(seeded_database, provider) as client:
        document = upload(client, SHIPPING, "shipping.txt").json()

        response = client.delete(f"/api/v1/knowledge/documents/{document['id']}")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["deleted"] is True
        assert body["document_id"] == document["id"]
        assert body["vectors_deleted"] >= 1

        assert client.get("/api/v1/knowledge/documents").json()["total"] == 0
        # With the vectors gone, the same question can no longer be answered.
        assert ask(client, "How long does express shipping take?").json()["status"] == "no_sources"


def test_deleting_an_unknown_document_returns_404(api_client: TestClient) -> None:
    response = api_client.delete("/api/v1/knowledge/documents/999999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_history_records_every_question_newest_first(seeded_database: str) -> None:
    provider = ScriptedProvider()
    with knowledge_client(seeded_database, provider) as client:
        upload(client, SHIPPING, "shipping.txt")
        ask(client, "How long does express shipping take?")
        ask(client, "What is the capital of France?")

        body = client.get("/api/v1/knowledge/history").json()

    assert body["total"] == 2
    assert [item["question"] for item in body["items"]] == [
        "What is the capital of France?",
        "How long does express shipping take?",
    ]
    answered = body["items"][1]
    assert answered["status"] == "answered"
    assert answered["grounded"] is True
    assert answered["citation_count"] == 1
    other = body["items"][0]
    assert other["status"] in {"answered", "no_sources", "insufficient_sources"}


# --- configuration ---------------------------------------------------------
def test_config_reports_the_real_backends_and_limits(api_client: TestClient) -> None:
    body = api_client.get("/api/v1/knowledge/config").json()

    assert body["llm_configured"] is False
    assert body["embedding"]["provider"] == "local-hash"
    assert body["embedding"]["semantic"] is False
    assert body["embedding"]["dimensions"] == 768
    assert body["vector_store"]["backend"] == "memory"
    assert body["vector_store"]["persistent"] is False
    assert body["vector_store"]["configured"] is False
    assert body["limits"]["chunk_size"] == 900
    assert body["limits"]["chunk_overlap"] == 150
    assert body["limits"]["max_upload_bytes"] == 10 * 1024 * 1024
    assert body["limits"]["max_top_k"] == 10


@pytest.mark.parametrize(
    "overrides",
    [{"knowledge_chunk_size": 100, "knowledge_chunk_overlap": 200}],
)
def test_inconsistent_chunk_settings_fail_fast(overrides: dict[str, int]) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)
