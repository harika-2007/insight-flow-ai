"""Knowledge base endpoints: upload, list, delete, ask, history and config.

Uploads are read in bounded chunks so an oversized file is rejected without
being fully buffered. ``GET /config`` exposes the embedding backend, vector store
and limits that are actually active, which is what the page uses to explain
degraded modes instead of pretending semantic search is running.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.provider import LLMProvider
from app.api.deps import (
    get_app_settings,
    get_db_session,
    get_embedding_provider,
    get_optional_llm_provider,
    get_vector_store,
)
from app.core.config import Settings
from app.knowledge.embeddings import EmbeddingProvider
from app.knowledge.errors import FileTooLargeError
from app.knowledge.vector_store import VectorStore
from app.models.knowledge import KnowledgeDocument, KnowledgeQueryHistory
from app.repositories.knowledge import KnowledgeRepository
from app.schemas.knowledge import (
    AnswerStatus,
    AskKnowledgeRequest,
    DeleteDocumentResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentStatus,
    EmbeddingConfig,
    KnowledgeAnswer,
    KnowledgeConfigResponse,
    KnowledgeHistoryEntry,
    KnowledgeHistoryResponse,
    KnowledgeLimits,
    VectorStoreConfig,
)
from app.services.knowledge import KnowledgeDependencies, KnowledgeService

router = APIRouter()

SessionDep = Annotated[AsyncSession, Depends(get_db_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
EmbeddingsDep = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]
VectorStoreDep = Annotated[VectorStore, Depends(get_vector_store)]
OptionalProviderDep = Annotated[LLMProvider | None, Depends(get_optional_llm_provider)]

READ_CHUNK_BYTES = 64 * 1024


def _service(
    session: AsyncSession,
    settings: Settings,
    embeddings: EmbeddingProvider,
    vector_store: VectorStore,
    provider: LLMProvider | None = None,
) -> KnowledgeService:
    return KnowledgeService(
        KnowledgeDependencies(
            settings=settings,
            embeddings=embeddings,
            vector_store=vector_store,
            repository=KnowledgeRepository(session),
            provider=provider,
        )
    )


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index a PDF, DOCX or TXT document",
)
async def upload(
    file: Annotated[UploadFile, File(description="PDF, DOCX or TXT document.")],
    session: SessionDep,
    settings: SettingsDep,
    embeddings: EmbeddingsDep,
    vector_store: VectorStoreDep,
) -> DocumentResponse:
    """Index a document.

    Request and content problems are rejected before anything is stored:
    ``415`` wrong type, ``413`` too large, ``409`` duplicate, ``422`` no
    extractable text. A failure after the row exists (embedding provider or
    vector store) returns ``502``/``503`` and leaves the row visible as
    ``failed`` with its reason, so the document list shows what happened.
    """
    content = await _read_limited(file, settings.knowledge_max_upload_bytes)
    service = _service(session, settings, embeddings, vector_store)
    document = await service.ingest(
        filename=file.filename or "document",
        content=content,
        declared_content_type=file.content_type,
    )
    return _document(document)


@router.get(
    "/documents",
    response_model=DocumentListResponse,
    summary="List indexed documents",
)
async def documents(
    session: SessionDep,
    settings: SettingsDep,
    embeddings: EmbeddingsDep,
    vector_store: VectorStoreDep,
    limit: Annotated[int, Query(ge=1, le=100, description="Documents to return.")] = 50,
) -> DocumentListResponse:
    service = _service(session, settings, embeddings, vector_store)
    items, total, ready = await service.documents(limit)
    return DocumentListResponse(
        items=[_document(item) for item in items],
        total=total,
        ready_count=ready,
    )


@router.delete(
    "/documents/{document_id}",
    response_model=DeleteDocumentResponse,
    summary="Delete a document and its vectors",
)
async def delete_document(
    document_id: int,
    session: SessionDep,
    settings: SettingsDep,
    embeddings: EmbeddingsDep,
    vector_store: VectorStoreDep,
) -> DeleteDocumentResponse:
    service = _service(session, settings, embeddings, vector_store)
    document, vectors_deleted = await service.delete(document_id)
    return DeleteDocumentResponse(
        document_id=document.id,
        deleted=True,
        vectors_deleted=vectors_deleted,
        filename=document.filename,
    )


@router.post(
    "/ask",
    response_model=KnowledgeAnswer,
    summary="Answer a question from the uploaded documents",
)
async def ask(
    payload: AskKnowledgeRequest,
    session: SessionDep,
    settings: SettingsDep,
    embeddings: EmbeddingsDep,
    vector_store: VectorStoreDep,
    provider: OptionalProviderDep,
) -> KnowledgeAnswer:
    """Retrieve relevant chunks and answer only from them.

    Responds ``503 llm_not_configured`` when no provider credential exists.
    An answer with ``status: insufficient_sources`` or ``no_sources`` carries no
    citations at all rather than a guess.
    """
    service = _service(session, settings, embeddings, vector_store, provider)
    return await service.ask(payload.question, top_k=payload.top_k)


@router.get(
    "/history",
    response_model=KnowledgeHistoryResponse,
    summary="Recent knowledge questions",
)
async def history(
    session: SessionDep,
    limit: Annotated[
        int, Query(ge=1, le=50, description="Number of recent questions to return.")
    ] = 10,
) -> KnowledgeHistoryResponse:
    repository = KnowledgeRepository(session)
    entries = await repository.recent_queries(limit)
    return KnowledgeHistoryResponse(
        items=[_history_entry(entry) for entry in entries],
        total=await repository.count_queries(),
    )


@router.get(
    "/config",
    response_model=KnowledgeConfigResponse,
    summary="Knowledge base capabilities and limits",
)
async def config(
    settings: SettingsDep,
    embeddings: EmbeddingsDep,
    vector_store: VectorStoreDep,
) -> KnowledgeConfigResponse:
    return KnowledgeConfigResponse(
        llm_configured=settings.llm_configured,
        embedding=EmbeddingConfig(
            provider=embeddings.name,
            model=embeddings.model,
            dimensions=embeddings.dimensions,
            semantic=embeddings.name != "local-hash",
        ),
        vector_store=VectorStoreConfig(
            backend=vector_store.backend,
            persistent=vector_store.persistent,
            collection=settings.qdrant_collection,
            configured=settings.vector_store_configured,
        ),
        limits=KnowledgeLimits(
            max_upload_bytes=settings.knowledge_max_upload_bytes,
            chunk_size=settings.knowledge_chunk_size,
            chunk_overlap=settings.knowledge_chunk_overlap,
            default_top_k=settings.knowledge_default_top_k,
            max_top_k=settings.knowledge_max_top_k,
            score_threshold=settings.knowledge_score_threshold,
        ),
    )


# -- helpers ----------------------------------------------------------------
async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read an upload without buffering more than the limit allows."""
    buffer = bytearray()
    while True:
        chunk = await file.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise FileTooLargeError(
                f"The uploaded file exceeds the {max_bytes} byte limit.",
                details={"max_bytes": max_bytes},
            )
    return bytes(buffer)


def _document(document: KnowledgeDocument) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        byte_size=document.byte_size,
        checksum=document.checksum,
        status=_as_status(document.status),
        page_count=document.page_count,
        chunk_count=document.chunk_count,
        char_count=document.char_count,
        embedding_provider=document.embedding_provider,
        embedding_model=document.embedding_model,
        error_code=document.error_code,
        error_message=document.error_message,
        created_at=document.created_at,
        processed_at=document.processed_at,
    )


def _history_entry(entry: KnowledgeQueryHistory) -> KnowledgeHistoryEntry:
    return KnowledgeHistoryEntry(
        id=entry.id,
        question=entry.question,
        status=_as_answer_status(entry.status),
        answer=entry.answer,
        grounded=entry.grounded,
        citation_count=entry.citation_count,
        source_count=entry.source_count,
        top_score=entry.top_score,
        duration_ms=entry.duration_ms,
        embedding_provider=entry.embedding_provider,
        error_code=entry.error_code,
        created_at=entry.created_at,
    )


def _as_status(value: str) -> DocumentStatus:
    try:
        return DocumentStatus(value)
    except ValueError:
        return DocumentStatus.failed


def _as_answer_status(value: str) -> AnswerStatus:
    try:
        return AnswerStatus(value)
    except ValueError:
        return AnswerStatus.failed
