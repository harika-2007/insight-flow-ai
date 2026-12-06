"""Read-only customer directory."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session
from app.schemas.common import Page
from app.schemas.filters import CustomerFilters
from app.schemas.records import CustomerRead
from app.services import records

router = APIRouter()


@router.get("", response_model=Page[CustomerRead], summary="List customers")
async def list_customers(
    filters: Annotated[CustomerFilters, Query()],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Page[CustomerRead]:
    """Paginated customers, filterable by city and segment and searchable by text."""
    return await records.list_customers(session, filters)
