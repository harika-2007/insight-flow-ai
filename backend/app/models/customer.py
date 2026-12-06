"""Customer aggregate."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import CustomerSegment
from app.models.types import enum_type

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.support_ticket import SupportTicket


class Customer(Base):
    """A person or organisation that buys from Novamart."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    city: Mapped[str] = mapped_column(String(80), index=True)
    registration_date: Mapped[date] = mapped_column(Date, index=True)
    customer_segment: Mapped[CustomerSegment] = mapped_column(
        enum_type(CustomerSegment, "customer_segment"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    orders: Mapped[list[Order]] = relationship(
        back_populates="customer",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    support_tickets: Mapped[list[SupportTicket]] = relationship(
        back_populates="customer",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Customer(id={self.id!r}, email={self.email!r})"
