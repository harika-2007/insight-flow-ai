"""Read-only analytics endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_app_settings, get_db_session
from app.core.config import Settings
from app.schemas.analytics import (
    CustomerSegmentsResponse,
    OverviewResponse,
    RevenueResponse,
    TopProductsResponse,
)
from app.services import analytics

router = APIRouter()

SessionDep = Annotated[AsyncSession, Depends(get_db_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


@router.get("/overview", response_model=OverviewResponse, summary="Business overview")
async def overview(
    session: SessionDep,
    settings: SettingsDep,
) -> OverviewResponse:
    """Headline metrics plus order and support-ticket status distributions."""
    return await analytics.overview(session, currency=settings.reporting_currency)


@router.get(
    "/revenue", response_model=RevenueResponse, summary="Monthly revenue trend"
)
async def revenue(
    session: SessionDep,
    settings: SettingsDep,
    months: Annotated[
        int, Query(ge=1, le=36, description="Number of calendar months ending today's dataset.")
    ] = 12,
) -> RevenueResponse:
    """Revenue per month for the last ``months`` months that contain paid orders."""
    return await analytics.revenue(
        session, months=months, currency=settings.reporting_currency
    )


@router.get(
    "/top-products", response_model=TopProductsResponse, summary="Best selling products"
)
async def top_products(
    session: SessionDep,
    settings: SettingsDep,
    limit: Annotated[int, Query(ge=1, le=20, description="Number of products.")] = 5,
) -> TopProductsResponse:
    """Top products by revenue, plus revenue by product category."""
    return await analytics.top_products(
        session, limit=limit, currency=settings.reporting_currency
    )


@router.get(
    "/customer-segments",
    response_model=CustomerSegmentsResponse,
    summary="Customer segment distribution",
)
async def customer_segments(
    session: SessionDep,
    settings: SettingsDep,
) -> CustomerSegmentsResponse:
    """Customer counts, share and revenue per segment."""
    return await analytics.customer_segments(
        session, currency=settings.reporting_currency
    )
