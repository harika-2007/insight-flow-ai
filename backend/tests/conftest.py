"""Shared test fixtures.

Unit tests run without a database or network access: settings are constructed
explicitly and never read the developer's real ``.env`` file.

PostgreSQL-backed tests need ``TEST_DATABASE_URL`` (an async SQLAlchemy URL) and
are skipped when it is absent. They run the real Alembic migrations and the real
seed function, so schema drift, SQL errors and seed regressions are caught.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Environment, Settings
from app.db.seed import reset_dataset, seed_database
from app.main import create_app
from app.models.knowledge import KnowledgeDocument, KnowledgeQueryHistory
from app.models.sql_history import SqlQueryHistory

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL_ENV = "TEST_DATABASE_URL"


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        _env_file=None,
        environment=Environment.test,
        database_url=None,
        llm_provider="gemini",
        gemini_api_key=None,
        log_level="WARNING",
    )


@pytest.fixture()
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def run_alembic(*arguments: str, url: str) -> subprocess.CompletedProcess[str]:
    """Run the Alembic CLI against ``url`` the same way an operator would."""
    environment = {
        **os.environ,
        "DATABASE_URL": url,
        "ENVIRONMENT": Environment.test.value,
        "LOG_LEVEL": "WARNING",
    }
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=BACKEND_DIR,
        env=environment,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )


@pytest.fixture(scope="session")
def pg_url() -> str:
    url = os.environ.get(TEST_DATABASE_URL_ENV, "").strip()
    if not url:
        pytest.skip(f"set {TEST_DATABASE_URL_ENV} to run PostgreSQL-backed tests")
    if not url.startswith("postgresql+asyncpg://"):
        raise pytest.UsageError(
            f"{TEST_DATABASE_URL_ENV} must use the async driver "
            "(postgresql+asyncpg://user:pass@host:port/db)"
        )
    return url


def _head_revision() -> str:
    """Revision the migration scripts consider current."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    return ScriptDirectory.from_config(config).get_current_head() or ""


async def _ensure_schema(url: str, engine: AsyncEngine) -> None:
    """Apply migrations when the database is missing or behind head.

    Comparing the stored revision with the script head (instead of probing for
    one table) means a newly added migration is applied to the test database
    automatically, including after a downgrade test.
    """
    current: str | None = None
    async with engine.connect() as connection:
        has_version = await connection.scalar(
            text("SELECT to_regclass('public.alembic_version')")
        )
        if has_version is not None:
            current = await connection.scalar(text("SELECT version_num FROM alembic_version"))
    if current != _head_revision():
        result = run_alembic("upgrade", "head", url=url)
        assert result.returncode == 0, result.stderr


@pytest.fixture()
async def seeded_database(pg_url: str) -> AsyncIterator[str]:
    """A migrated database emptied and re-seeded with the NovaMart dataset."""
    engine = create_async_engine(pg_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        await _ensure_schema(pg_url, engine)
        async with factory() as session:
            await reset_dataset(session)
            # Agent history and knowledge documents are not part of the dataset,
            # but tests assert on them.
            await session.execute(delete(SqlQueryHistory))
            await session.execute(delete(KnowledgeQueryHistory))
            await session.execute(delete(KnowledgeDocument))
            await session.commit()
            await seed_database(session)
        yield pg_url
    finally:
        await engine.dispose()


@pytest.fixture()
async def db_session(seeded_database: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(seeded_database, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            yield session
    finally:
        await engine.dispose()


@pytest.fixture()
def api_client(seeded_database: str) -> Iterator[TestClient]:
    """The real application wired to the seeded PostgreSQL test database."""
    api_settings = Settings(
        _env_file=None,
        environment=Environment.test,
        database_url=seeded_database,
        llm_provider="gemini",
        gemini_api_key=None,
        log_level="WARNING",
    )
    with TestClient(create_app(api_settings)) as test_client:
        yield test_client
