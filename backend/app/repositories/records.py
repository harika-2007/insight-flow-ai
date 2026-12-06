"""SQL for the paginated business-record listings.

Repositories own query construction; services own pagination arithmetic and the
mapping to API contracts. Only read statements are issued here.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.customer import Customer
from app.models.order import Order
from app.models.product import Product
from app.models.support_ticket import SupportTicket
from app.repositories.base import PageWindow, fetch_page
from app.schemas.filters import (
    CustomerFilters,
    OrderFilters,
    ProductFilters,
    SupportTicketFilters,
)

_ONE_DAY = timedelta(days=1)


def _like(value: str) -> str:
    return f"%{value.strip().lower()}%"


async def list_customers(
    session: AsyncSession, filters: CustomerFilters
) -> tuple[Sequence[Customer], int]:
    statement: Select[tuple[Customer]] = select(Customer)

    if filters.search:
        pattern = _like(filters.search)
        statement = statement.where(
            or_(
                func.lower(Customer.full_name).like(pattern),
                func.lower(Customer.email).like(pattern),
                func.lower(Customer.city).like(pattern),
            )
        )
    if filters.city:
        statement = statement.where(
            func.lower(Customer.city) == filters.city.strip().lower()
        )
    if filters.segment is not None:
        statement = statement.where(Customer.customer_segment == filters.segment)

    sort_columns = {
        "full_name": Customer.full_name,
        "city": Customer.city,
        "registration_date": Customer.registration_date,
        "created_at": Customer.created_at,
    }
    column = sort_columns[filters.sort]
    statement = statement.order_by(
        column.asc() if filters.order == "asc" else column.desc(), Customer.id
    )
    return await fetch_page(
        session, statement, PageWindow(filters.page, filters.page_size)
    )


async def list_products(
    session: AsyncSession, filters: ProductFilters
) -> tuple[Sequence[Product], int]:
    statement: Select[tuple[Product]] = select(Product)

    if filters.search:
        pattern = _like(filters.search)
        statement = statement.where(
            or_(
                func.lower(Product.name).like(pattern),
                func.lower(Product.description).like(pattern),
            )
        )
    if filters.category:
        statement = statement.where(
            func.lower(Product.category) == filters.category.strip().lower()
        )
    if filters.min_price is not None:
        statement = statement.where(Product.unit_price >= filters.min_price)
    if filters.max_price is not None:
        statement = statement.where(Product.unit_price <= filters.max_price)
    if filters.in_stock is True:
        statement = statement.where(Product.stock_quantity > 0)
    elif filters.in_stock is False:
        statement = statement.where(Product.stock_quantity == 0)

    sort_columns = {
        "name": Product.name,
        "category": Product.category,
        "unit_price": Product.unit_price,
        "stock_quantity": Product.stock_quantity,
        "created_at": Product.created_at,
    }
    column = sort_columns[filters.sort]
    statement = statement.order_by(
        column.asc() if filters.order == "asc" else column.desc(), Product.id
    )
    return await fetch_page(
        session, statement, PageWindow(filters.page, filters.page_size)
    )


async def list_orders(
    session: AsyncSession, filters: OrderFilters
) -> tuple[Sequence[Order], int]:
    # The customer name is part of the contract, so it is eagerly loaded:
    # async sessions cannot lazy-load while a response is being serialized.
    statement = select(Order).options(selectinload(Order.customer))

    if filters.customer_id is not None:
        statement = statement.where(Order.customer_id == filters.customer_id)
    if filters.status is not None:
        statement = statement.where(Order.status == filters.status)
    if filters.date_from is not None:
        statement = statement.where(
            Order.order_date >= datetime.combine(filters.date_from, time.min, tzinfo=UTC)
        )
    if filters.date_to is not None:
        statement = statement.where(
            Order.order_date
            < datetime.combine(filters.date_to, time.min, tzinfo=UTC) + _ONE_DAY
        )
    if filters.min_total is not None:
        statement = statement.where(Order.total_amount >= filters.min_total)
    if filters.max_total is not None:
        statement = statement.where(Order.total_amount <= filters.max_total)

    sort_columns = {
        "order_date": Order.order_date,
        "total_amount": Order.total_amount,
        "created_at": Order.created_at,
    }
    column = sort_columns[filters.sort]
    statement = statement.order_by(
        column.asc() if filters.order == "asc" else column.desc(), Order.id
    )
    return await fetch_page(
        session, statement, PageWindow(filters.page, filters.page_size)
    )


async def list_support_tickets(
    session: AsyncSession, filters: SupportTicketFilters
) -> tuple[Sequence[SupportTicket], int]:
    statement = select(SupportTicket).options(selectinload(SupportTicket.customer))

    if filters.customer_id is not None:
        statement = statement.where(SupportTicket.customer_id == filters.customer_id)
    if filters.status is not None:
        statement = statement.where(SupportTicket.status == filters.status)
    if filters.priority is not None:
        statement = statement.where(SupportTicket.priority == filters.priority)
    if filters.category:
        statement = statement.where(
            func.lower(SupportTicket.category) == filters.category.strip().lower()
        )
    if filters.search:
        statement = statement.where(
            func.lower(SupportTicket.subject).like(_like(filters.search))
        )

    sort_columns = {
        "created_at": SupportTicket.created_at,
        "status": SupportTicket.status,
        "priority": SupportTicket.priority,
    }
    column = sort_columns[filters.sort]
    statement = statement.order_by(
        column.asc() if filters.order == "asc" else column.desc(), SupportTicket.id
    )
    return await fetch_page(
        session, statement, PageWindow(filters.page, filters.page_size)
    )
