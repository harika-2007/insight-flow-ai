"""Read-only order history."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session
from app.schemas.common import Page
from app.schemas.filters import OrderFilters
from app.schemas.records import OrderRead
from app.services import records

router = APIRouter()


@router.get("", response_model=Page[OrderRead], summary="List orders")
async def list_orders(
    filters: Annotated[OrderFilters, Query()],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Page[OrderRead]:
    """Paginated orders with status, customer, date range and amount filters."""
    return await records.list_orders(session, filters)
