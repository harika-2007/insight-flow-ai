"""Persistence for SQL agent runs.

History is written with the application's own (writable) session; the read-only
role used for generated statements cannot see or touch this table.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sql_history import SqlQueryHistory

_QUESTION_MAX = 1000
_SQL_MAX = 20_000
_EXPLANATION_MAX = 2000


class SqlHistoryRepository:
    """Insert and read stored agent runs for one session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        *,
        question: str,
        status: str,
        intent: str | None,
        sql: str | None,
        row_count: int,
        duration_ms: float | None,
        explanation: str | None,
        chart_type: str | None,
        error_code: str | None,
    ) -> SqlQueryHistory:
        """Persist one run and return the stored row."""
        entry = SqlQueryHistory(
            question=question[:_QUESTION_MAX],
            status=status,
            intent=intent,
            sql=sql[:_SQL_MAX] if sql else None,
            row_count=max(0, row_count),
            duration_ms=duration_ms,
            explanation=explanation[:_EXPLANATION_MAX] if explanation else None,
            chart_type=chart_type,
            error_code=error_code,
        )
        self._session.add(entry)
        await self._session.commit()
        await self._session.refresh(entry)
        return entry

    async def recent(self, limit: int) -> list[SqlQueryHistory]:
        """Return the newest runs first."""
        statement = (
            select(SqlQueryHistory)
            .order_by(SqlQueryHistory.created_at.desc(), SqlQueryHistory.id.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(statement)).all())

    async def count(self) -> int:
        total = await self._session.scalar(select(func.count()).select_from(SqlQueryHistory))
        return int(total or 0)
