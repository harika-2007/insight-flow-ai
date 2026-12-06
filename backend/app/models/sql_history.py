"""Audit trail for questions asked of the SQL agent.

The row records what was asked, what SQL was produced, whether the guard
accepted it and how the run ended. The statement itself is stored so a wrong or
blocked answer can be reviewed; no credentials, provider payloads or raw
provider responses are kept.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

QUERY_STATUSES: tuple[str, ...] = ("succeeded", "rejected", "out_of_scope", "failed")


class SqlQueryHistory(Base):
    """One completed (or refused) SQL agent run."""

    __tablename__ = "sql_query_history"
    __table_args__ = (
        CheckConstraint(
            "status IN ('succeeded', 'rejected', 'out_of_scope', 'failed')",
            name="status_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(String(1000))
    sql: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    chart_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"SqlQueryHistory(id={self.id!r}, status={self.status!r})"
