"""PostgreSQL records for the knowledge base.

Vectors live in Qdrant; PostgreSQL holds the document's identity, its processing
status and the reason when processing failed. The row is what a client lists, so
a failed upload stays visible with its error instead of disappearing.

``KnowledgeQueryHistory`` stores what was asked and how the answer was grounded
(citation count and best similarity score) so retrieval quality can be reviewed
without keeping chat transcripts of unrelated data.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

DOCUMENT_STATUSES: tuple[str, ...] = ("processing", "ready", "failed")
ANSWER_STATUSES: tuple[str, ...] = (
    "answered",
    "insufficient_sources",
    "no_sources",
    "failed",
)


class KnowledgeDocument(Base):
    """One uploaded document and its indexing state."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('processing', 'ready', 'failed')",
            name="status_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(128))
    byte_size: Mapped[int] = mapped_column(Integer)
    # SHA-256 of the uploaded bytes: the same file uploaded twice is rejected.
    checksum: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    char_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    embedding_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"KnowledgeDocument(id={self.id!r}, status={self.status!r})"


class KnowledgeQueryHistory(Base):
    """One question answered from the knowledge base."""

    __tablename__ = "knowledge_query_history"
    __table_args__ = (
        CheckConstraint(
            "status IN ('answered', 'insufficient_sources', 'no_sources', 'failed')",
            name="status_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(32), index=True)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    grounded: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    citation_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    source_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    top_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    embedding_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    # Reserved for a later milestone that streams token usage; kept nullable so
    # the schema does not have to change to start recording it.
    total_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"KnowledgeQueryHistory(id={self.id!r}, status={self.status!r})"
