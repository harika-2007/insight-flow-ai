"""Validated query parameters for the versioned read endpoints.

FastAPI binds these models to the query string, so every filter is validated
before a database session is used and the OpenAPI document lists it. Invalid
values produce the standard ``validation_error`` envelope instead of a 500.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import CustomerSegment, OrderStatus, SupportPriority, SupportStatus
from app.schemas.common import SortOrder


class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1, description="1-based page number.")
    page_size: int = Field(default=20, ge=1, le=100, description="Rows per page (max 100).")


class CustomerFilters(PaginationParams):
    search: str | None = Field(
        default=None, min_length=1, max_length=100, description="Matches name, email or city."
    )
    city: str | None = Field(default=None, min_length=1, max_length=80)
    segment: CustomerSegment | None = None
    sort: Literal["full_name", "city", "registration_date", "created_at"] = "registration_date"
    order: SortOrder = "desc"


class ProductFilters(PaginationParams):
    search: str | None = Field(
        default=None, min_length=1, max_length=100, description="Matches name or description."
    )
    category: str | None = Field(default=None, min_length=1, max_length=64)
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    in_stock: bool | None = Field(default=None, description="Only products with stock > 0.")
    sort: Literal["name", "category", "unit_price", "stock_quantity", "created_at"] = "name"
    order: SortOrder = "asc"


class OrderFilters(PaginationParams):
    customer_id: int | None = Field(default=None, ge=1)
    status: OrderStatus | None = None
    date_from: date | None = Field(default=None, description="Inclusive lower bound (UTC).")
    date_to: date | None = Field(default=None, description="Inclusive upper bound (UTC).")
    min_total: Decimal | None = Field(default=None, ge=0)
    max_total: Decimal | None = Field(default=None, ge=0)
    sort: Literal["order_date", "total_amount", "created_at"] = "order_date"
    order: SortOrder = "desc"


class SupportTicketFilters(PaginationParams):
    customer_id: int | None = Field(default=None, ge=1)
    status: SupportStatus | None = None
    priority: SupportPriority | None = None
    category: str | None = Field(default=None, min_length=1, max_length=64)
    search: str | None = Field(default=None, min_length=1, max_length=100)
    sort: Literal["created_at", "status", "priority"] = "created_at"
    order: SortOrder = "desc"
