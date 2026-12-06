"""Seed the NovaMart demonstration dataset.

Development command only - it is not part of application startup::

    uv run python -m scripts.seed            # upsert, idempotent
    uv run python -m scripts.seed --reset    # truncate first, then seed

Requires ``DATABASE_URL`` (see ``.env.example``) and an applied migration.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.core.config import get_settings
from app.db.seed import reset_dataset, seed_database
from app.db.session import Database


async def run(*, reset: bool) -> int:
    settings = get_settings()
    if not settings.database_url:
        print(
            "DATABASE_URL is not set. Export it or put it in .env before seeding.",
            file=sys.stderr,
        )
        return 2

    database = Database(settings.database_url)
    try:
        async with database.session_factory() as session:
            if reset:
                await reset_dataset(session)
                await session.commit()
                print("Existing business rows removed.")
            result = await seed_database(session)
    except Exception as error:  # noqa: BLE001 - command boundary, report and exit
        print(f"Seeding failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    finally:
        await database.dispose()

    print(
        "Seeded NovaMart dataset: "
        f"{result.customers} customers, {result.products} products, "
        f"{result.orders} orders, {result.order_items} order items, "
        f"{result.support_tickets} support tickets."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the NovaMart demo dataset.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing business rows before seeding (development only).",
    )
    arguments = parser.parse_args()
    return asyncio.run(run(reset=arguments.reset))


if __name__ == "__main__":
    raise SystemExit(main())
