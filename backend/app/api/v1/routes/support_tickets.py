"""Read-only support ticket queue."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session
from app.schemas.common import Page
from app.schemas.filters import SupportTicketFilters
from app.schemas.records import SupportTicketRead
from app.services import records

router = APIRouter()


@router.get("", response_model=Page[SupportTicketRead], summary="List support tickets")
async def list_support_tickets(
    filters: Annotated[SupportTicketFilters, Query()],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> Page[SupportTicketRead]:
    """Paginated tickets, filterable by status, priority, category and customer."""
    return await records.list_support_tickets(session, filters)
