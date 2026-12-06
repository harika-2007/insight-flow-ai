"""Application service for the knowledge base.

``ingest`` validates, chunks, embeds and stores a document, recording the
document's status at each step. ``ask`` retrieves chunks and asks the model to
answer from them, then rebuilds every citation from the retrieved text.

Grounding is enforced here, not by the prompt: a citation number outside the
retrieved range is discarded, and an answer without a surviving citation is
reported as ``insufficient_sources`` with no citations at all. When retrieval
finds nothing, the model is not called — there is nothing to ground an answer in.
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.ai.json_reply import parse_json_object
from app.ai.provider import LLMMessage, LLMProvider, LLMRequest
from app.core.config import Settings
from app.core.errors import (
    AppError,
    LLMNotConfiguredError,
    LLMProviderError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.knowledge.chunking import chunk_pages
from app.knowledge.embeddings import EmbeddingProvider
from app.knowledge.errors import (
    DuplicateDocumentError,
    EmptyDocumentError,
    KnowledgeIngestionError,
    VectorStoreError,
)
from app.knowledge.extraction import extract_document
from app.knowledge.prompts import answer_prompt, system_prompt
from app.knowledge.retrieval import KnowledgeRetriever
from app.knowledge.types import RetrievedChunk, VectorPoint, point_id
from app.knowledge.vector_store import VectorStore
from app.models.knowledge import KnowledgeDocument
from app.repositories.knowledge import KnowledgeRepository
from app.schemas.knowledge import (
    AnswerStatus,
    KnowledgeAnswer,
    RetrievalStep,
    SourceReference,
)

logger = get_logger(__name__)

EXCERPT_CHARS = 320
MAX_CITATIONS = 6


@dataclass(frozen=True, slots=True)
class KnowledgeDependencies:
    """Collaborators needed by one knowledge request."""

    settings: Settings
    embeddings: EmbeddingProvider
    vector_store: VectorStore
    repository: KnowledgeRepository
    provider: LLMProvider | None = None


@dataclass(slots=True)
class _Run:
    """Mutable scratch state for one answer."""

    trace: list[RetrievalStep] = field(default_factory=list)
    retrieval_ms: float = 0.0
    generation_ms: float = 0.0


class KnowledgeService:
    """Owns the document lifecycle and the answer pipeline."""

    def __init__(self, dependencies: KnowledgeDependencies) -> None:
        self._settings = dependencies.settings
        self._embeddings = dependencies.embeddings
        self._vector_store = dependencies.vector_store
        self._repository = dependencies.repository
        self._provider = dependencies.provider

    # -- ingestion ----------------------------------------------------------
    async def ingest(
        self,
        *,
        filename: str,
        content: bytes,
        declared_content_type: str | None = None,
    ) -> KnowledgeDocument:
        """Validate, chunk, embed and store one upload.

        Request-level failures (type, size, duplicate) raise before a row exists.
        Content-level failures keep a ``failed`` row so the UI can show why.
        """
        extracted = extract_document(
            content,
            filename,
            max_bytes=self._settings.knowledge_max_upload_bytes,
            declared_content_type=declared_content_type,
        )

        existing = await self._repository.find_by_checksum(extracted.checksum)
        if existing is not None:
            raise DuplicateDocumentError(
                details={"document_id": existing.id, "filename": existing.filename}
            )

        document = await self._repository.create_processing(
            filename=extracted.filename,
            content_type=extracted.content_type,
            byte_size=extracted.byte_size,
            checksum=extracted.checksum,
            page_count=extracted.page_count,
            char_count=extracted.char_count,
        )

        try:
            chunks = chunk_pages(
                extracted.pages,
                chunk_size=self._settings.knowledge_chunk_size,
                overlap=self._settings.knowledge_chunk_overlap,
            )
            if not chunks:
                raise EmptyDocumentError("No text chunks could be produced from the document.")

            vectors = await self._embeddings.embed_documents([chunk.text for chunk in chunks])
            if len(vectors) != len(chunks):
                raise KnowledgeIngestionError("Embedding count did not match chunk count.")

            await self._vector_store.ensure_ready(self._embeddings.dimensions)
            points = [
                VectorPoint(
                    id=point_id(extracted.checksum, chunk.index),
                    vector=vector,
                    payload={
                        "document_id": document.id,
                        "document_name": extracted.filename,
                        "page_number": chunk.page_number,
                        "chunk_index": chunk.index,
                        "text": chunk.text,
                        "checksum": extracted.checksum,
                    },
                )
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]
            written = await self._vector_store.upsert(points)
        except AppError as exc:
            await self._repository.mark_failed(
                document, code=exc.code, message=exc.message
            )
            logger.warning(
                "document ingestion failed",
                extra={"document_id": document.id, "error_code": exc.code},
            )
            raise
        except Exception as exc:  # unexpected parser/vector failure
            await self._repository.mark_failed(
                document,
                code="knowledge_ingestion_failed",
                message="The document could not be indexed.",
            )
            logger.exception(
                "unexpected ingestion failure", extra={"document_id": document.id}
            )
            raise KnowledgeIngestionError() from exc

        ready = await self._repository.mark_ready(
            document,
            chunk_count=written,
            embedding_provider=self._embeddings.name,
            embedding_model=self._embeddings.model,
        )
        logger.info(
            "document indexed",
            extra={
                "document_id": ready.id,
                "chunks": ready.chunk_count,
                "pages": ready.page_count,
                "embedding_provider": self._embeddings.name,
            },
        )
        return ready

    # -- listing and deletion ----------------------------------------------
    async def documents(self, limit: int) -> tuple[list[KnowledgeDocument], int, int]:
        """Recent documents, total stored, and how many are ready."""
        documents = await self._repository.list_recent(limit)
        total = await self._repository.count_documents()
        ready = await self._repository.count_ready()
        return documents, total, ready

    async def delete(self, document_id: int) -> tuple[KnowledgeDocument, int]:
        """Delete a document's metadata and its vectors."""
        document = await self._repository.get(document_id)
        if document is None:
            raise NotFoundError(f"Document {document_id} does not exist.")

        vectors_deleted = 0
        try:
            vectors_deleted = await self._vector_store.delete_document(document_id)
        except VectorStoreError:
            # The metadata row is the source of truth for what is listed; a
            # vector store outage must not leave an undeletable document.
            logger.warning(
                "vector deletion failed; deleting metadata only",
                extra={"document_id": document_id},
            )
        await self._repository.delete_document(document)
        logger.info(
            "document deleted",
            extra={"document_id": document_id, "vectors_deleted": vectors_deleted},
        )
        return document, vectors_deleted

    # -- answering ----------------------------------------------------------
    async def ask(self, question: str, *, top_k: int | None = None) -> KnowledgeAnswer:
        """Retrieve, answer from the retrieved chunks, and cite only what exists."""
        started = time.perf_counter()
        created_at = datetime.now(tz=UTC)
        if self._provider is None:
            raise LLMNotConfiguredError()

        limit = top_k or self._settings.knowledge_default_top_k
        limit = min(limit, self._settings.knowledge_max_top_k)
        run = _Run()

        try:
            retriever = KnowledgeRetriever(
                embeddings=self._embeddings,
                vector_store=self._vector_store,
                score_threshold=self._settings.knowledge_score_threshold,
            )
            outcome = await retriever.search(question, top_k=limit)
            run.retrieval_ms = outcome.embed_duration_ms + outcome.search_duration_ms
            run.trace.extend(
                [
                    RetrievalStep(
                        node="embed_question",
                        status="completed",
                        duration_ms=outcome.embed_duration_ms,
                        detail=f"{outcome.query_dimensions} dimensions · {self._embeddings.name}",
                    ),
                    RetrievalStep(
                        node="retrieve_chunks",
                        status="completed",
                        duration_ms=outcome.search_duration_ms,
                        detail=(
                            f"{len(outcome.chunks)} chunks from "
                            f"{len({chunk.document_id for chunk in outcome.chunks})} documents"
                        ),
                    ),
                ]
            )

            if outcome.is_empty:
                answer = self._build_answer(
                    question=question,
                    status=AnswerStatus.no_sources,
                    answer=(
                        "The uploaded documents do not contain anything relevant to this "
                        "question, so no answer was generated."
                    ),
                    citations=[],
                    chunks=outcome.chunks,
                    run=run,
                    started=started,
                    created_at=created_at,
                    grounded=False,
                    model=None,
                )
                await self._record(answer)
                return answer

            generation_started = time.perf_counter()
            response = await self._provider.generate(
                LLMRequest(
                    messages=[
                        LLMMessage("system", system_prompt()),
                        LLMMessage("user", answer_prompt(question, outcome.chunks)),
                    ],
                    response_format="json",
                    max_output_tokens=800,
                    temperature=0.0,
                    metadata={"step": "answer_question"},
                )
            )
            run.generation_ms = round((time.perf_counter() - generation_started) * 1000, 2)

            payload = parse_json_object(response.text)
            answer_text = str(payload.get("answer") or "").strip()
            if not answer_text:
                raise LLMProviderError("The model returned an empty answer.")

            claimed_grounded = payload.get("grounded") is not False
            citations = _resolve_citations(payload.get("citations"), outcome.chunks)
            grounded = claimed_grounded and bool(citations)
            if not grounded:
                citations = []

            run.trace.append(
                RetrievalStep(
                    node="generate_answer",
                    status="completed",
                    duration_ms=run.generation_ms,
                    detail=(
                        f"{len(citations)} citation(s) · {response.model}"
                        if grounded
                        else "model reported the sources are insufficient"
                    ),
                )
            )

            answer = self._build_answer(
                question=question,
                status=AnswerStatus.answered if grounded else AnswerStatus.insufficient_sources,
                answer=answer_text,
                citations=citations,
                chunks=outcome.chunks,
                run=run,
                started=started,
                created_at=created_at,
                grounded=grounded,
                model=response.model,
            )
            await self._record(answer)
            return answer

        except AppError as exc:
            await self._repository.record_query(
                question=question,
                status=AnswerStatus.failed.value,
                answer=None,
                grounded=False,
                citation_count=0,
                source_count=0,
                top_score=None,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                embedding_provider=self._embeddings.name,
                error_code=exc.code,
            )
            raise

    # -- helpers ------------------------------------------------------------
    def _build_answer(
        self,
        *,
        question: str,
        status: AnswerStatus,
        answer: str,
        citations: Sequence[SourceReference],
        chunks: Sequence[RetrievedChunk],
        run: _Run,
        started: float,
        created_at: datetime,
        grounded: bool,
        model: str | None,
    ) -> KnowledgeAnswer:
        return KnowledgeAnswer(
            question=question,
            status=status,
            answer=answer,
            grounded=grounded,
            citations=list(citations),
            source_count=len(chunks),
            top_score=chunks[0].score if chunks else None,
            embedding_provider=self._embeddings.name,
            embedding_model=self._embeddings.model,
            vector_backend=self._vector_store.backend,
            model=model,
            retrieval_duration_ms=round(run.retrieval_ms, 2),
            generation_duration_ms=round(run.generation_ms, 2),
            total_duration_ms=round((time.perf_counter() - started) * 1000, 2),
            trace=run.trace,
            created_at=created_at,
        )

    async def _record(self, answer: KnowledgeAnswer) -> None:
        await self._repository.record_query(
            question=answer.question,
            status=answer.status.value,
            answer=answer.answer,
            grounded=answer.grounded,
            citation_count=len(answer.citations),
            source_count=answer.source_count,
            top_score=answer.top_score,
            duration_ms=answer.total_duration_ms,
            embedding_provider=answer.embedding_provider,
            error_code=None,
        )
        logger.info(
            "knowledge answer",
            extra={
                "status": answer.status.value,
                "grounded": answer.grounded,
                "citations": len(answer.citations),
                "sources": answer.source_count,
                "top_score": answer.top_score,
                "total_duration_ms": answer.total_duration_ms,
            },
        )


def _resolve_citations(
    raw: object, chunks: Sequence[RetrievedChunk]
) -> list[SourceReference]:
    """Map the model's citation numbers onto chunks that were actually retrieved.

    Out-of-range, duplicated or non-numeric numbers are dropped. The returned
    objects are built from the chunk text and metadata, so document names, page
    numbers and quotes can only come from real stored sources.
    """
    if not isinstance(raw, list):
        return []

    picked: list[int] = []
    for value in raw:
        number: int | None = None
        if isinstance(value, bool):
            number = None
        elif isinstance(value, int):
            number = value
        elif isinstance(value, str) and value.strip().isdigit():
            number = int(value.strip())
        if number is None or not 1 <= number <= len(chunks):
            continue
        if number in picked:
            continue
        picked.append(number)
        if len(picked) >= MAX_CITATIONS:
            break

    citations: list[SourceReference] = []
    for number in picked:
        chunk = chunks[number - 1]
        citations.append(
            SourceReference(
                number=number,
                document_id=chunk.document_id,
                document_name=chunk.document_name,
                page_number=chunk.page_number,
                chunk_index=chunk.chunk_index,
                score=round(chunk.score, 4),
                excerpt=_excerpt(chunk.text),
            )
        )
    return citations


def _excerpt(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", text).strip()
    if len(collapsed) <= EXCERPT_CHARS:
        return collapsed
    return collapsed[:EXCERPT_CHARS].rstrip() + "…"
