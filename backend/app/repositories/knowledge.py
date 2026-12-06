"""Persistence for knowledge documents and grounded-answer history."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.knowledge.errors import DuplicateDocumentError
from app.models.knowledge import KnowledgeDocument, KnowledgeQueryHistory

_ERROR_MESSAGE_MAX = 1000
_ANSWER_MAX = 4000


class KnowledgeRepository:
    """Document metadata and query history for one session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- documents ----------------------------------------------------------
    async def create_processing(
        self,
        *,
        filename: str,
        content_type: str,
        byte_size: int,
        checksum: str,
        page_count: int,
        char_count: int,
    ) -> KnowledgeDocument:
        """Insert the row before indexing so progress is observable."""
        document = KnowledgeDocument(
            filename=filename,
            content_type=content_type,
            byte_size=byte_size,
            checksum=checksum,
            status="processing",
            page_count=page_count,
            char_count=char_count,
        )
        self._session.add(document)
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            existing = await self.find_by_checksum(checksum)
            raise DuplicateDocumentError(
                details={
                    "document_id": existing.id if existing else None,
                    "filename": existing.filename if existing else None,
                }
            ) from exc
        await self._session.refresh(document)
        return document

    async def mark_ready(
        self,
        document: KnowledgeDocument,
        *,
        chunk_count: int,
        embedding_provider: str,
        embedding_model: str,
    ) -> KnowledgeDocument:
        document.status = "ready"
        document.chunk_count = max(0, chunk_count)
        document.embedding_provider = embedding_provider
        document.embedding_model = embedding_model
        document.error_code = None
        document.error_message = None
        document.processed_at = datetime.now(tz=UTC)
        await self._session.commit()
        await self._session.refresh(document)
        return document

    async def mark_failed(
        self, document: KnowledgeDocument, *, code: str, message: str
    ) -> KnowledgeDocument:
        document.status = "failed"
        document.error_code = code
        document.error_message = message[:_ERROR_MESSAGE_MAX]
        document.processed_at = datetime.now(tz=UTC)
        await self._session.commit()
        await self._session.refresh(document)
        return document

    async def find_by_checksum(self, checksum: str) -> KnowledgeDocument | None:
        return await self._session.scalar(
            select(KnowledgeDocument).where(KnowledgeDocument.checksum == checksum)
        )

    async def get(self, document_id: int) -> KnowledgeDocument | None:
        return await self._session.get(KnowledgeDocument, document_id)

    async def list_recent(self, limit: int) -> list[KnowledgeDocument]:
        statement = (
            select(KnowledgeDocument)
            .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(statement)).all())

    async def count_documents(self) -> int:
        total = await self._session.scalar(
            select(func.count()).select_from(KnowledgeDocument)
        )
        return int(total or 0)

    async def count_ready(self) -> int:
        total = await self._session.scalar(
            select(func.count())
            .select_from(KnowledgeDocument)
            .where(KnowledgeDocument.status == "ready")
        )
        return int(total or 0)

    async def delete_document(self, document: KnowledgeDocument) -> None:
        await self._session.execute(
            delete(KnowledgeDocument).where(KnowledgeDocument.id == document.id)
        )
        await self._session.commit()

    # -- history ------------------------------------------------------------
    async def record_query(
        self,
        *,
        question: str,
        status: str,
        answer: str | None,
        grounded: bool,
        citation_count: int,
        source_count: int,
        top_score: float | None,
        duration_ms: float | None,
        embedding_provider: str | None,
        error_code: str | None,
    ) -> KnowledgeQueryHistory:
        entry = KnowledgeQueryHistory(
            question=question[:1000],
            status=status,
            answer=answer[:_ANSWER_MAX] if answer else None,
            grounded=grounded,
            citation_count=max(0, citation_count),
            source_count=max(0, source_count),
            top_score=top_score,
            duration_ms=duration_ms,
            embedding_provider=embedding_provider,
            error_code=error_code,
        )
        self._session.add(entry)
        await self._session.commit()
        await self._session.refresh(entry)
        return entry

    async def recent_queries(self, limit: int) -> list[KnowledgeQueryHistory]:
        statement = (
            select(KnowledgeQueryHistory)
            .order_by(
                KnowledgeQueryHistory.created_at.desc(), KnowledgeQueryHistory.id.desc()
            )
            .limit(limit)
        )
        return list((await self._session.scalars(statement)).all())

    async def count_queries(self) -> int:
        total = await self._session.scalar(
            select(func.count()).select_from(KnowledgeQueryHistory)
        )
        return int(total or 0)
