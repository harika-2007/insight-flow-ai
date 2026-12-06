"""Versioned HTTP surface (``/api/v1``).

Versioning the resource endpoints keeps the unversioned health probes stable for
infrastructure while the business API can evolve.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routes import (
    analytics,
    customers,
    knowledge,
    orders,
    products,
    sql,
    support_tickets,
)

v1_router = APIRouter()
v1_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
v1_router.include_router(customers.router, prefix="/customers", tags=["customers"])
v1_router.include_router(products.router, prefix="/products", tags=["products"])
v1_router.include_router(orders.router, prefix="/orders", tags=["orders"])
v1_router.include_router(
    support_tickets.router, prefix="/support-tickets", tags=["support-tickets"]
)
v1_router.include_router(sql.router, prefix="/sql", tags=["sql"])
v1_router.include_router(knowledge.router, prefix="/knowledge", tags=["knowledge"])
