"""Support ticket aggregate."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import SupportPriority, SupportStatus
from app.models.types import enum_type

if TYPE_CHECKING:
    from app.models.customer import Customer


class SupportTicket(Base):
    """A customer request handled by the support team."""

    __tablename__ = "support_tickets"
    __table_args__ = (
        Index("ix_support_tickets_status_created_at", "status", "created_at"),
        Index("ix_support_tickets_priority_status", "priority", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    subject: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(64), index=True)
    priority: Mapped[SupportPriority] = mapped_column(
        enum_type(SupportPriority, "support_priority"), index=True
    )
    status: Mapped[SupportStatus] = mapped_column(
        enum_type(SupportStatus, "support_status"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    customer: Mapped[Customer] = relationship(back_populates="support_tickets")

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"SupportTicket(id={self.id!r}, status={self.status!r})"
