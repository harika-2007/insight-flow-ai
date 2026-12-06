"""Response contracts for the business records exposed by the read API."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    CustomerSegment,
    OrderStatus,
    SupportPriority,
    SupportStatus,
)
from app.schemas.common import Money

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.support_ticket import SupportTicket


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    city: str
    registration_date: date
    customer_segment: CustomerSegment
    created_at: datetime


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    description: str
    unit_price: Money
    stock_quantity: int
    created_at: datetime


class OrderRead(BaseModel):
    """Order plus the customer name, so a table needs no second request."""

    id: int
    customer_id: int
    customer_name: str
    order_date: datetime
    status: OrderStatus
    total_amount: Money = Field(description="Order-level total; never rebuilt from line items.")

    @classmethod
    def from_model(cls, order: Order) -> OrderRead:
        return cls(
            id=order.id,
            customer_id=order.customer_id,
            customer_name=order.customer.full_name,
            order_date=order.order_date,
            status=order.status,
            total_amount=order.total_amount,
        )


class SupportTicketRead(BaseModel):
    id: int
    customer_id: int
    customer_name: str
    subject: str
    category: str
    priority: SupportPriority
    status: SupportStatus
    created_at: datetime

    @classmethod
    def from_model(cls, ticket: SupportTicket) -> SupportTicketRead:
        return cls(
            id=ticket.id,
            customer_id=ticket.customer_id,
            customer_name=ticket.customer.full_name,
            subject=ticket.subject,
            category=ticket.category,
            priority=ticket.priority,
            status=ticket.status,
            created_at=ticket.created_at,
        )
