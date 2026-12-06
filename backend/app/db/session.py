"""Async SQLAlchemy engine and session ownership.

The engine is created once per process during application startup and disposed
on shutdown. Routes obtain sessions through ``app.api.deps.get_db_session``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.logging import get_logger

logger = get_logger(__name__)


class Database:
    """Owns the connection pool for one process."""

    def __init__(self, url: str, *, echo: bool = False) -> None:
        if not url.startswith("postgresql+asyncpg://"):
            raise ValueError(
                "Database requires an async PostgreSQL URL (postgresql+asyncpg://...)."
            )
        self._engine: AsyncEngine = create_async_engine(
            url,
            echo=echo,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)

    @property
    def engine(self) -> AsyncEngine:
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Session factory for scripts and background work that need a unit of work."""
        return self._session_factory

    async def ping(self) -> None:
        """Raise if the database cannot serve a trivial read."""
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        await self._engine.dispose()
        logger.info("database connection pool disposed")

    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._session_factory() as session:
            yield session
