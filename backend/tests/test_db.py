"""The database wrapper must reject misconfiguration without connecting."""

from __future__ import annotations

import pytest

from app.db.session import Database


def test_sync_driver_url_is_rejected() -> None:
    with pytest.raises(ValueError, match="async PostgreSQL URL"):
        Database("postgresql://user:pass@localhost:5432/insightflow")


def test_engine_is_not_connected_eagerly() -> None:
    database = Database("postgresql+asyncpg://user:pass@127.0.0.1:5432/insightflow")

    # Creating the wrapper must not open a socket; the pool connects lazily.
    assert database.engine.url.drivername == "postgresql+asyncpg"
    assert database.engine.pool.checkedin() == 0
