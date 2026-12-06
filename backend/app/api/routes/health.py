"""Liveness and readiness endpoints.

Liveness answers "is the process up?". Readiness answers "can it serve traffic?"
and reports each dependency explicitly, so a missing database is visible instead
of silently reported as healthy.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.health import (
    CheckStatus,
    LivenessResponse,
    ReadinessResponse,
    ServiceStatus,
)

router = APIRouter()
logger = get_logger(__name__)


@router.get("/live", response_model=LivenessResponse, summary="Liveness probe")
async def liveness(request: Request) -> LivenessResponse:
    settings: Settings = request.app.state.settings
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe with dependency checks",
)
async def readiness(request: Request) -> JSONResponse:
    settings: Settings = request.app.state.settings
    database = getattr(request.app.state, "db", None)

    checks: dict[str, CheckStatus] = {}
    if database is None:
        checks["database"] = CheckStatus.not_configured
    else:
        try:
            await database.ping()
        except Exception:
            logger.exception("readiness check failed: database ping")
            checks["database"] = CheckStatus.error
        else:
            checks["database"] = CheckStatus.ok

    if CheckStatus.error in checks.values():
        overall = ServiceStatus.error
    elif CheckStatus.not_configured in checks.values():
        overall = ServiceStatus.degraded
    else:
        overall = ServiceStatus.ready

    payload = ReadinessResponse(
        status=overall,
        version=settings.app_version,
        checks=checks,
        llm_configured=settings.llm_configured,
    )
    http_status = (
        status.HTTP_503_SERVICE_UNAVAILABLE
        if overall is ServiceStatus.error
        else status.HTTP_200_OK
    )
    return JSONResponse(
        status_code=http_status,
        content=payload.model_dump(mode="json"),
    )
