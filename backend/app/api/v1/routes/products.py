"""Read-only product catalogue."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session
from app.schemas.common import Page
from app.schemas.filters import ProductFilters
from app.schemas.records import ProductRead
from app.services import records

router = APIRouter()


@router.get("", response_model=Page[ProductRead], summary="List products")
async def list_products(
    filters: Annotated[ProductFilters, Query()],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Page[ProductRead]:
    """Paginated catalogue with category, price and stock filters."""
    return await records.list_products(session, filters)
