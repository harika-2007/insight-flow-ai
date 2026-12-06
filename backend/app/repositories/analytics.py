"""Aggregate SQL for the analytics endpoints.

Every revenue figure here comes from ``orders.total_amount``; line-item joins
are used only for product and category breakdowns, where one row per sold unit
is the intended grain. Joining items into a total would multiply orders by their
line count, so the two grains are never mixed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer
from app.models.enums import (
    OPEN_SUPPORT_STATUSES,
    REVENUE_ORDER_STATUSES,
    CustomerSegment,
    OrderStatus,
    SupportStatus,
)
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.product import Product
from app.models.support_ticket import SupportTicket


@dataclass(frozen=True, slots=True)
class OverviewTotals:
    total_revenue: Decimal
    paid_orders: int
    total_orders: int
    total_customers: int
    total_products: int
    total_tickets: int
    open_tickets: int


@dataclass(frozen=True, slots=True)
class MonthlyRevenueRow:
    period: str
    revenue: Decimal
    orders: int


@dataclass(frozen=True, slots=True)
class ProductRevenueRow:
    product_id: int
    name: str
    category: str
    units: int
    revenue: Decimal


@dataclass(frozen=True, slots=True)
class CategoryRevenueRow:
    category: str
    units: int
    revenue: Decimal


@dataclass(frozen=True, slots=True)
class SegmentCountRow:
    segment: CustomerSegment
    customers: int


@dataclass(frozen=True, slots=True)
class SegmentRevenueRow:
    segment: CustomerSegment
    revenue: Decimal


@dataclass(frozen=True, slots=True)
class OrderStatusRow:
    status: OrderStatus
    count: int


@dataclass(frozen=True, slots=True)
class TicketStatusRow:
    status: SupportStatus
    count: int


async def overview_totals(session: AsyncSession) -> OverviewTotals:
    """All headline metrics in a single statement, using scalar subqueries."""
    paid = Order.status.in_(REVENUE_ORDER_STATUSES)
    open_tickets = SupportTicket.status.in_(OPEN_SUPPORT_STATUSES)

    statement = select(
        select(func.coalesce(func.sum(Order.total_amount), 0))
        .where(paid)
        .scalar_subquery()
        .label("total_revenue"),
        select(func.count(Order.id)).where(paid).scalar_subquery().label("paid_orders"),
        select(func.count(Order.id)).scalar_subquery().label("total_orders"),
        select(func.count(Customer.id)).scalar_subquery().label("total_customers"),
        select(func.count(Product.id)).scalar_subquery().label("total_products"),
        select(func.count(SupportTicket.id)).scalar_subquery().label("total_tickets"),
        select(func.count(SupportTicket.id))
        .where(open_tickets)
        .scalar_subquery()
        .label("open_tickets"),
    )
    row = (await session.execute(statement)).one()
    return OverviewTotals(
        total_revenue=Decimal(row.total_revenue),
        paid_orders=int(row.paid_orders),
        total_orders=int(row.total_orders),
        total_customers=int(row.total_customers),
        total_products=int(row.total_products),
        total_tickets=int(row.total_tickets),
        open_tickets=int(row.open_tickets),
    )


async def latest_order_date(session: AsyncSession) -> datetime | None:
    statement = select(func.max(Order.order_date))
    return await session.scalar(statement)


async def latest_revenue_order_date(session: AsyncSession) -> datetime | None:
    statement = select(func.max(Order.order_date)).where(
        Order.status.in_(REVENUE_ORDER_STATUSES)
    )
    return await session.scalar(statement)


async def monthly_revenue(
    session: AsyncSession, *, since: datetime
) -> list[MonthlyRevenueRow]:
    """Revenue grouped by calendar month in UTC.

    ``timezone('UTC', ...)`` drops the offset before ``date_trunc`` so the month
    boundary does not depend on the database server's time zone setting.
    """
    month = func.date_trunc("month", func.timezone("UTC", Order.order_date))
    statement = (
        select(
            month.label("period"),
            func.coalesce(func.sum(Order.total_amount), 0).label("revenue"),
            func.count(Order.id).label("orders"),
        )
        .where(Order.status.in_(REVENUE_ORDER_STATUSES))
        .where(Order.order_date >= since)
        .group_by(month)
        .order_by(month)
    )
    rows = (await session.execute(statement)).all()
    return [
        MonthlyRevenueRow(
            period=row.period.strftime("%Y-%m"),
            revenue=Decimal(row.revenue),
            orders=int(row.orders),
        )
        for row in rows
    ]


async def product_revenue(
    session: AsyncSession, *, limit: int
) -> list[ProductRevenueRow]:
    revenue = func.sum(OrderItem.quantity * OrderItem.unit_price).label("revenue")
    units = func.sum(OrderItem.quantity).label("units")
    statement = (
        select(Product.id, Product.name, Product.category, units, revenue)
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.status.in_(REVENUE_ORDER_STATUSES))
        .group_by(Product.id, Product.name, Product.category)
        .order_by(revenue.desc(), Product.name)
        .limit(limit)
    )
    rows = (await session.execute(statement)).all()
    return [
        ProductRevenueRow(
            product_id=row.id,
            name=row.name,
            category=row.category,
            units=int(row.units),
            revenue=Decimal(row.revenue),
        )
        for row in rows
    ]


async def category_revenue(session: AsyncSession) -> list[CategoryRevenueRow]:
    revenue = func.sum(OrderItem.quantity * OrderItem.unit_price).label("revenue")
    units = func.sum(OrderItem.quantity).label("units")
    statement = (
        select(Product.category, units, revenue)
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.status.in_(REVENUE_ORDER_STATUSES))
        .group_by(Product.category)
        .order_by(revenue.desc(), Product.category)
    )
    rows = (await session.execute(statement)).all()
    return [
        CategoryRevenueRow(
            category=row.category, units=int(row.units), revenue=Decimal(row.revenue)
        )
        for row in rows
    ]


async def segment_customer_counts(session: AsyncSession) -> list[SegmentCountRow]:
    statement = (
        select(Customer.customer_segment, func.count(Customer.id).label("customers"))
        .group_by(Customer.customer_segment)
        .order_by(func.count(Customer.id).desc(), Customer.customer_segment)
    )
    rows = (await session.execute(statement)).all()
    return [
        SegmentCountRow(segment=row.customer_segment, customers=int(row.customers))
        for row in rows
    ]


async def segment_revenue(session: AsyncSession) -> list[SegmentRevenueRow]:
    statement = (
        select(
            Customer.customer_segment,
            func.coalesce(func.sum(Order.total_amount), 0).label("revenue"),
        )
        .join(Order, Order.customer_id == Customer.id)
        .where(Order.status.in_(REVENUE_ORDER_STATUSES))
        .group_by(Customer.customer_segment)
    )
    rows = (await session.execute(statement)).all()
    return [
        SegmentRevenueRow(segment=row.customer_segment, revenue=Decimal(row.revenue))
        for row in rows
    ]


async def order_status_counts(session: AsyncSession) -> list[OrderStatusRow]:
    # The label avoids ``count``: ``Row.count`` resolves to ``tuple.count``.
    statement = (
        select(Order.status, func.count(Order.id).label("row_count"))
        .group_by(Order.status)
        .order_by(func.count(Order.id).desc(), Order.status)
    )
    rows = (await session.execute(statement)).all()
    return [
        OrderStatusRow(status=row.status, count=int(row.row_count)) for row in rows
    ]


async def ticket_status_counts(session: AsyncSession) -> list[TicketStatusRow]:
    statement = (
        select(SupportTicket.status, func.count(SupportTicket.id).label("row_count"))
        .group_by(SupportTicket.status)
        .order_by(func.count(SupportTicket.id).desc(), SupportTicket.status)
    )
    rows = (await session.execute(statement)).all()
    return [
        TicketStatusRow(status=row.status, count=int(row.row_count)) for row in rows
    ]
