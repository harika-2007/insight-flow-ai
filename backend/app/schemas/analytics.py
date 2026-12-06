"""Response contracts for the analytics endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import CustomerSegment, OrderStatus, SupportStatus
from app.schemas.common import Money


class OverviewMetrics(BaseModel):
    """Headline numbers, all derived from the database in one query round trip."""

    total_revenue: Money = Field(description="Sum of paid, shipped and delivered orders.")
    paid_orders: int = Field(description="Orders counting towards revenue.")
    total_orders: int
    total_customers: int
    total_products: int
    average_order_value: Money = Field(description="total_revenue / paid_orders.")
    revenue_per_customer: Money = Field(description="total_revenue / total_customers.")
    total_support_tickets: int
    open_support_tickets: int = Field(description="Tickets that are open or in progress.")


class OrderStatusCount(BaseModel):
    status: OrderStatus
    count: int


class TicketStatusCount(BaseModel):
    status: SupportStatus
    count: int


class OverviewResponse(BaseModel):
    company: str
    currency: str
    latest_order: datetime | None = Field(
        description="Most recent order date in the dataset, or null when empty."
    )
    metrics: OverviewMetrics
    orders_by_status: list[OrderStatusCount]
    support_tickets_by_status: list[TicketStatusCount]


class RevenueWindow(BaseModel):
    start: str = Field(description="First month in the series (YYYY-MM).")
    end: str = Field(description="Last month in the series (YYYY-MM).")


class RevenuePoint(BaseModel):
    period: str = Field(description="Calendar month in UTC (YYYY-MM).")
    revenue: Money
    orders: int
    average_order_value: Money


class RevenueResponse(BaseModel):
    currency: str
    granularity: Literal["month"] = "month"
    window: RevenueWindow | None
    points: list[RevenuePoint]
    total_revenue: Money
    paid_orders: int


class ProductSales(BaseModel):
    product_id: int
    name: str
    category: str
    units_sold: int
    revenue: Money


class CategoryRevenue(BaseModel):
    category: str
    units_sold: int
    revenue: Money
    share: float = Field(ge=0, le=1, description="Share of total item revenue.")


class TopProductsResponse(BaseModel):
    currency: str
    limit: int
    items: list[ProductSales]
    by_category: list[CategoryRevenue]


class SegmentBreakdown(BaseModel):
    segment: CustomerSegment
    customer_count: int
    share: float = Field(ge=0, le=1, description="Share of all customers.")
    revenue: Money
    average_revenue_per_customer: Money


class CustomerSegmentsResponse(BaseModel):
    currency: str
    total_customers: int
    items: list[SegmentBreakdown]
