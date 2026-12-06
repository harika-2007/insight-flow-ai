"""HTTP contracts for the knowledge base.

Every answer states how it was produced: which embedding backend ran, which
vector store served the search, the similarity score of each cited chunk and
whether the model claimed grounding. A citation always carries the document
name and, when the source format has pages, the page number.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class DocumentStatus(StrEnum):
    """Processing state of one uploaded document."""

    processing = "processing"
    ready = "ready"
    failed = "failed"


class AnswerStatus(StrEnum):
    """How one knowledge question ended."""

    answered = "answered"
    insufficient_sources = "insufficient_sources"
    no_sources = "no_sources"
    failed = "failed"


class AskKnowledgeRequest(BaseModel):
    """A question about the uploaded documents."""

    question: str = Field(
        min_length=3,
        max_length=500,
        description="Question to answer from the uploaded documents.",
    )
    top_k: int | None = Field(
        default=None,
        ge=1,
        le=20,
        description="Chunks to retrieve; defaults to the server configuration.",
    )


class DocumentResponse(BaseModel):
    """One stored document."""

    id: int
    filename: str
    content_type: str
    byte_size: int = Field(ge=0)
    checksum: str
    status: DocumentStatus
    page_count: int = Field(ge=0)
    chunk_count: int = Field(ge=0)
    char_count: int = Field(ge=0)
    embedding_provider: str | None = None
    embedding_model: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    processed_at: datetime | None = None


class DocumentListResponse(BaseModel):
    """Documents, newest first."""

    items: list[DocumentResponse]
    total: int = Field(ge=0, description="Documents stored.")
    ready_count: int = Field(ge=0, description="Documents that finished indexing.")


class DeleteDocumentResponse(BaseModel):
    """Result of deleting a document and its vectors."""

    document_id: int
    deleted: bool
    vectors_deleted: int = Field(ge=0)
    filename: str


class SourceReference(BaseModel):
    """One cited chunk, rebuilt from the retrieved text rather than the model's words."""

    number: int = Field(ge=1, description="Citation number used in the answer, e.g. [2].")
    document_id: int
    document_name: str
    page_number: int | None = Field(
        default=None, description="Page in the source PDF, when the format has pages."
    )
    chunk_index: int
    score: float = Field(description="Cosine similarity between question and chunk.")
    excerpt: str = Field(description="Verbatim start of the cited chunk.")


class RetrievalStep(BaseModel):
    """One stage of the answer pipeline, with the time it took."""

    node: str
    status: Literal["completed", "failed"]
    duration_ms: float = Field(ge=0)
    detail: str | None = None


class KnowledgeAnswer(BaseModel):
    """A grounded answer with its sources."""

    question: str
    status: AnswerStatus
    answer: str = Field(description="Answer text, or why none could be given.")
    grounded: bool = Field(
        description="True only when the answer cites at least one retrieved chunk."
    )
    citations: list[SourceReference] = Field(default_factory=list)
    source_count: int = Field(ge=0, description="Chunks retrieved before answering.")
    top_score: float | None = Field(
        default=None, description="Similarity of the best retrieved chunk."
    )
    embedding_provider: str
    embedding_model: str
    vector_backend: str
    model: str | None = Field(default=None, description="Answering model, when one ran.")
    retrieval_duration_ms: float = Field(ge=0)
    generation_duration_ms: float = Field(ge=0)
    total_duration_ms: float = Field(ge=0)
    trace: list[RetrievalStep] = Field(default_factory=list)
    created_at: datetime


class KnowledgeHistoryEntry(BaseModel):
    """One stored knowledge question."""

    id: int
    question: str
    status: AnswerStatus
    answer: str | None = None
    grounded: bool
    citation_count: int = Field(ge=0)
    source_count: int = Field(ge=0)
    top_score: float | None = None
    duration_ms: float | None = None
    embedding_provider: str | None = None
    error_code: str | None = None
    created_at: datetime


class KnowledgeHistoryResponse(BaseModel):
    """Recent questions, newest first."""

    items: list[KnowledgeHistoryEntry]
    total: int = Field(ge=0)


class EmbeddingConfig(BaseModel):
    """The embedding backend that will actually run."""

    provider: str = Field(description='"gemini" or "local-hash".')
    model: str
    dimensions: int
    semantic: bool = Field(
        description="False for the deterministic lexical fallback, which matches "
        "vocabulary rather than meaning."
    )


class VectorStoreConfig(BaseModel):
    """Where vectors are kept."""

    backend: str = Field(description='"qdrant" or "memory".')
    persistent: bool = Field(description="False when vectors are lost on restart.")
    collection: str
    configured: bool = Field(description="True when QDRANT_URL is set.")


class KnowledgeLimits(BaseModel):
    """Active upload and retrieval limits, so the UI can state the real rules."""

    max_upload_bytes: int
    chunk_size: int
    chunk_overlap: int
    default_top_k: int
    max_top_k: int
    score_threshold: float


class KnowledgeConfigResponse(BaseModel):
    """Capabilities and limits of the knowledge base."""

    llm_configured: bool
    embedding: EmbeddingConfig
    vector_store: VectorStoreConfig
    limits: KnowledgeLimits
