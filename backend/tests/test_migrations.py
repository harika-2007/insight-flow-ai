"""The first migration must apply, reverse cleanly and stay in sync with the models."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.conftest import BACKEND_DIR, run_alembic

BUSINESS_TABLES = (
    "customers",
    "products",
    "orders",
    "order_items",
    "support_tickets",
)


def head_revision() -> str:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(Path(BACKEND_DIR) / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None, "expected at least one migration revision"
    return head


async def _existing_tables(url: str) -> set[str]:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            present = set()
            for table in BUSINESS_TABLES:
                if await connection.scalar(text(f"SELECT to_regclass('public.{table}')")):
                    present.add(table)
            return present
    finally:
        await engine.dispose()


async def test_migration_downgrades_and_upgrades(pg_url: str) -> None:
    downgrade = run_alembic("downgrade", "base", url=pg_url)
    assert downgrade.returncode == 0, downgrade.stderr
    assert await _existing_tables(pg_url) == set()

    upgrade = run_alembic("upgrade", "head", url=pg_url)
    assert upgrade.returncode == 0, upgrade.stderr
    assert await _existing_tables(pg_url) == set(BUSINESS_TABLES)

    engine = create_async_engine(pg_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            stamped = await connection.scalar(text("SELECT version_num FROM alembic_version"))
    finally:
        await engine.dispose()
    assert stamped == head_revision()


async def test_migration_matches_the_models(pg_url: str) -> None:
    """``alembic check`` fails when a model change has no migration."""
    upgrade = run_alembic("upgrade", "head", url=pg_url)
    assert upgrade.returncode == 0, upgrade.stderr

    check = run_alembic("check", url=pg_url)
    assert check.returncode == 0, check.stdout + check.stderr


async def test_constraints_and_indexes_exist(pg_url: str) -> None:
    engine = create_async_engine(pg_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            checks = await connection.scalars(
                text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conname LIKE 'ck_%' ORDER BY conname"
                )
            )
            names = set(checks)
            indexes = set(
                await connection.scalars(
                    text(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE tablename IN ('orders', 'order_items', 'support_tickets')"
                    )
                )
            )
    finally:
        await engine.dispose()

    assert {
        "ck_products_unit_price_non_negative",
        "ck_products_stock_quantity_non_negative",
        "ck_orders_total_amount_non_negative",
        "ck_order_items_quantity_positive",
        "ck_order_items_unit_price_non_negative",
    } <= names
    assert {
        "ix_orders_status_order_date",
        "ix_orders_customer_id",
        "ix_support_tickets_status_created_at",
        "ix_order_items_product_id",
    } <= indexes


@pytest.mark.parametrize("table", BUSINESS_TABLES)
async def test_primary_key_columns_are_integer_sequences(pg_url: str, table: str) -> None:
    engine = create_async_engine(pg_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            data_type = await connection.scalar(
                text(
                    "SELECT data_type FROM information_schema.columns "
                    "WHERE table_name = :table AND column_name = 'id'"
                ),
                {"table": table},
            )
    finally:
        await engine.dispose()
    assert data_type == "integer"
