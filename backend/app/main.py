"""Application factory and ASGI entrypoint (``app.main:app``)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.provider import build_llm_provider
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import Database
from app.knowledge.embeddings import build_embedding_provider
from app.knowledge.vector_store import build_vector_store

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Explicit settings make tests deterministic."""
    resolved = settings or get_settings()
    configure_logging(resolved.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved
        app.state.db = None
        app.state.sql_db = None
        if resolved.database_configured and resolved.database_url:
            app.state.db = Database(resolved.database_url, echo=resolved.database_echo)
            logger.info("database engine created", extra={"environment": resolved.environment})
        else:
            logger.warning("no database configured; readiness reports degraded")

        if resolved.sql_database_url:
            app.state.sql_db = Database(resolved.sql_database_url)
            logger.info("read-only SQL engine created")
        else:
            logger.warning(
                "SQL_DATABASE_URL is not set; generated SQL runs on the application "
                "connection with a READ ONLY transaction"
            )

        app.state.llm_provider = build_llm_provider(resolved)
        if app.state.llm_provider is None:
            logger.warning("no LLM credential configured; AI features are disabled")

        app.state.embeddings = build_embedding_provider(resolved)
        app.state.vector_store = build_vector_store(resolved)
        if app.state.embeddings.name == "local-hash":
            logger.warning(
                "no Gemini credential for embeddings; using the deterministic "
                "local-hash backend (lexical, not semantic)"
            )
        if not resolved.vector_store_configured:
            logger.warning(
                "QDRANT_URL is not set; documents are indexed in memory and are "
                "lost when the process exits"
            )
        logger.info(
            "application started",
            extra={
                "service": resolved.app_name,
                "version": resolved.app_version,
                "environment": resolved.environment,
            },
        )
        try:
            yield
        finally:
            if app.state.sql_db is not None:
                await app.state.sql_db.dispose()
            if app.state.db is not None:
                await app.state.db.dispose()
            logger.info("application stopped")

    app = FastAPI(
        title=resolved.app_name,
        version=resolved.app_version,
        description=(
            "Autonomous enterprise intelligence platform API. "
            "AI capabilities are reported as configured or not configured; "
            "nothing is simulated."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
        openapi_url=f"{resolved.api_prefix}/openapi.json",
    )

    register_exception_handlers(app, debug=resolved.debug)

    # Added first so RequestContextMiddleware wraps CORS and can tag every response.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContextMiddleware)

    app.include_router(api_router, prefix=resolved.api_prefix)

    @app.get("/", include_in_schema=False)
    async def service_root() -> dict[str, str]:
        return {
            "service": resolved.app_name,
            "version": resolved.app_version,
            "docs": "/docs",
            "health": f"{resolved.api_prefix}/health/live",
        }

    return app


app = create_app()
