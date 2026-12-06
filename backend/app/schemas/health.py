"""Health and readiness response contracts."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import Environment


class ServiceStatus(StrEnum):
    ready = "ready"
    degraded = "degraded"
    error = "error"


class CheckStatus(StrEnum):
    ok = "ok"
    not_configured = "not_configured"
    error = "error"


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = Field(description="Human readable service name.")
    version: str = Field(description="Deployed application version.")
    environment: Environment = Field(description="Deployment environment.")


class ReadinessResponse(BaseModel):
    status: ServiceStatus = Field(
        description="ready when every configured dependency is healthy; "
        "degraded when a dependency is not configured; error when a check failed."
    )
    version: str
    checks: dict[str, CheckStatus] = Field(
        description="Per-dependency result keyed by dependency name."
    )
    llm_configured: bool = Field(
        description="True when an LLM provider credential is present. "
        "False means AI features are disabled, not simulated."
    )
