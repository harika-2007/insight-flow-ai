"""Aggregate API router.

Feature routers are mounted here; keeping one aggregation point means the
application's HTTP surface is readable in a single file.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import health
from app.api.v1.router import v1_router

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(v1_router, prefix="/v1")
