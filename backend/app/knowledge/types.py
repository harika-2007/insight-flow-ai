"""Value types shared by the knowledge pipeline.

They are plain frozen dataclasses rather than Pydantic models: they describe
internal work (extracted pages, chunks, retrieval hits), while the HTTP
contracts live in ``app.schemas.knowledge``.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ContentPage:
    """Cleaned text for one page (PDF) or the whole file (DOCX, TXT)."""

    text: str
    page_number: int | None


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """A validated upload, ready to be chunked."""

    filename: str
    content_type: str
    byte_size: int
    checksum: str
    pages: tuple[ContentPage, ...]
    char_count: int
    page_count: int

    @property
    def text(self) -> str:
        """Full text, used by tests and by keyword fallbacks."""
        return "\n\n".join(page.text for page in self.pages if page.text)


@dataclass(frozen=True, slots=True)
class Chunk:
    """One retrievable unit of text, with the page it came from."""

    index: int
    text: str
    page_number: int | None
    char_start: int
    char_end: int


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """A similarity hit, resolved against stored document metadata."""

    document_id: int
    document_name: str
    page_number: int | None
    chunk_index: int
    text: str
    score: float


@dataclass(frozen=True, slots=True)
class VectorPoint:
    """A vector plus the payload needed to build a citation."""

    id: str
    vector: list[float]
    payload: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VectorMatch:
    """One similarity search result, before metadata resolution."""

    id: str
    score: float
    payload: dict[str, object] = field(default_factory=dict)


def content_checksum(content: bytes) -> str:
    """Stable identity for a file's bytes, used to reject duplicates."""
    return hashlib.sha256(content).hexdigest()


def point_id(checksum: str, chunk_index: int) -> str:
    """Deterministic Qdrant point id (a UUID) for one chunk."""
    import uuid

    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"insightflow:doc:{checksum}:{chunk_index}"))
