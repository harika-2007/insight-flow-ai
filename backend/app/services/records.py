"""Read use cases for the business records.

Each function validates nothing itself (query models already did), calls one
repository query and maps rows to the response contract, so routers stay purely
HTTP-facing.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import records as records_repo
from app.schemas.common import Page
from app.schemas.filters import (
    CustomerFilters,
    OrderFilters,
    ProductFilters,
    SupportTicketFilters,
)
from app.schemas.records import CustomerRead, OrderRead, ProductRead, SupportTicketRead
from app.services.pagination import build_page


async def list_customers(
    session: AsyncSession, filters: CustomerFilters
) -> Page[CustomerRead]:
    rows, total = await records_repo.list_customers(session, filters)
    return build_page(
        [CustomerRead.model_validate(row) for row in rows],
        page=filters.page,
        page_size=filters.page_size,
        total=total,
    )


async def list_products(
    session: AsyncSession, filters: ProductFilters
) -> Page[ProductRead]:
    rows, total = await records_repo.list_products(session, filters)
    return build_page(
        [ProductRead.model_validate(row) for row in rows],
        page=filters.page,
        page_size=filters.page_size,
        total=total,
    )


async def list_orders(session: AsyncSession, filters: OrderFilters) -> Page[OrderRead]:
    rows, total = await records_repo.list_orders(session, filters)
    return build_page(
        [OrderRead.from_model(row) for row in rows],
        page=filters.page,
        page_size=filters.page_size,
        total=total,
    )


async def list_support_tickets(
    session: AsyncSession, filters: SupportTicketFilters
) -> Page[SupportTicketRead]:
    rows, total = await records_repo.list_support_tickets(session, filters)
    return build_page(
        [SupportTicketRead.from_model(row) for row in rows],
        page=filters.page,
        page_size=filters.page_size,
        total=total,
    )
