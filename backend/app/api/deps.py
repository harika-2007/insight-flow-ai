"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.provider import LLMProvider
from app.core.config import Settings
from app.core.errors import DatabaseUnavailableError, LLMNotConfiguredError
from app.db.session import Database
from app.knowledge.embeddings import EmbeddingProvider
from app.knowledge.vector_store import VectorStore
from app.sql_guard.catalog import APPROVED_TABLE_NAMES
from app.sql_guard.executor import ReadOnlyExecutor
from app.sql_guard.validator import SQLGuard


def get_app_settings(request: Request) -> Settings:
    """Return the settings instance the application was created with."""
    return request.app.state.settings


def get_database(request: Request) -> Database:
    database: Database | None = getattr(request.app.state, "db", None)
    if database is None:
        raise DatabaseUnavailableError("No database is configured for this deployment.")
    return database


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a request-scoped session; routes must not commit writes implicitly."""
    database = get_database(request)
    async for session in database.session():
        yield session


def get_llm_provider(request: Request) -> LLMProvider:
    """Return the configured provider, or refuse the request when there is none.

    AI endpoints never fall back to canned output: a deployment without a
    credential answers ``503 llm_not_configured`` and says so.
    """
    provider: LLMProvider | None = getattr(request.app.state, "llm_provider", None)
    if provider is None:
        raise LLMNotConfiguredError()
    return provider


def get_optional_llm_provider(request: Request) -> LLMProvider | None:
    """Return the provider when one is configured, without refusing the request.

    Document upload must work in a deployment that has no generation credential,
    so only the endpoints that actually call a model use ``get_llm_provider``.
    """
    return getattr(request.app.state, "llm_provider", None)


def get_embedding_provider(request: Request) -> EmbeddingProvider:
    """Return the embedding backend chosen at startup."""
    provider: EmbeddingProvider | None = getattr(request.app.state, "embeddings", None)
    if provider is None:  # pragma: no cover - always built in the lifespan
        raise DatabaseUnavailableError("No embedding provider is configured.")
    return provider


def get_vector_store(request: Request) -> VectorStore:
    """Return the vector store chosen at startup."""
    store: VectorStore | None = getattr(request.app.state, "vector_store", None)
    if store is None:  # pragma: no cover - always built in the lifespan
        raise DatabaseUnavailableError("No vector store is configured.")
    return store


def get_sql_guard(settings: Settings = Depends(get_app_settings)) -> SQLGuard:
    """Build the guard from settings, bound to the approved catalogue."""
    return SQLGuard(
        allowed_tables=APPROVED_TABLE_NAMES,
        default_row_limit=settings.sql_default_row_limit,
        max_row_limit=settings.sql_max_rows,
    )


def get_sql_executor(
    request: Request, settings: Settings = Depends(get_app_settings)
) -> ReadOnlyExecutor:
    """Return an executor bound to the read-only engine.

    ``SQL_DATABASE_URL`` (a SELECT-only role) is preferred; without it the
    application engine is used, where the READ ONLY transaction and the
    statement timeout are still enforced.
    """
    database: Database | None = getattr(request.app.state, "sql_db", None)
    if database is None:
        database = get_database(request)
    return ReadOnlyExecutor(
        database.engine, statement_timeout_ms=settings.sql_statement_timeout_ms
    )
