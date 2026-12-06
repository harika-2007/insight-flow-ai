"""The demo dataset must be realistic, internally consistent and reproducible."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import (
    CUSTOMER_COUNT,
    ORDER_COUNT,
    PRODUCT_COUNT,
    SUPPORT_TICKET_COUNT,
    build_dataset,
    reset_dataset,
    seed_database,
)
from app.models.enums import (
    OPEN_SUPPORT_STATUSES,
    REVENUE_ORDER_STATUSES,
    CustomerSegment,
    OrderStatus,
    SupportPriority,
    SupportStatus,
)

DIGEST_TABLES = ("customers", "products", "orders", "order_items", "support_tickets")

# Created timestamps depend on when the rows were inserted, so the digest covers
# the business columns only.
DIGEST_COLUMNS = {
    "customers": "id, full_name, email, city, registration_date, customer_segment",
    "products": "id, name, category, description, unit_price, stock_quantity",
    "orders": "id, customer_id, order_date, status, total_amount",
    "order_items": "id, order_id, product_id, quantity, unit_price",
    "support_tickets": "id, customer_id, subject, category, priority, status, created_at",
}


async def table_digests(session: AsyncSession) -> dict[str, str | None]:
    digests: dict[str, str | None] = {}
    for table in DIGEST_TABLES:
        columns = DIGEST_COLUMNS[table]
        digests[table] = await session.scalar(
            text(
                f"SELECT md5(string_agg(row_to_json(t)::text, '|' ORDER BY t.id)) "
                f"FROM (SELECT {columns} FROM {table}) AS t"
            )
        )
    return digests


def test_dataset_has_the_requested_shape() -> None:
    data = build_dataset()

    assert len(data.customers) == CUSTOMER_COUNT == 50
    assert len(data.products) == PRODUCT_COUNT == 20
    assert len(data.orders) == ORDER_COUNT == 200
    assert len(data.support_tickets) == SUPPORT_TICKET_COUNT == 50
    assert len(data.order_items) >= ORDER_COUNT

    assert len({row["email"] for row in data.customers}) == 50
    assert all(row["email"].endswith("@novamart.example") for row in data.customers)
    assert {row["customer_segment"] for row in data.customers} == set(CustomerSegment)
    assert {row["status"] for row in data.orders} == set(OrderStatus)
    assert {row["priority"] for row in data.support_tickets} == set(SupportPriority)
    assert {row["status"] for row in data.support_tickets} == set(SupportStatus)
    assert len({row["city"] for row in data.customers}) >= 8
    assert len({row["category"] for row in data.products}) >= 5
    assert len({row["order_date"].strftime("%Y-%m") for row in data.orders}) == 18


def test_dataset_totals_are_internally_consistent() -> None:
    data = build_dataset()
    order_totals: dict[int, Decimal] = {}
    for item in data.order_items:
        order_totals[item["order_id"]] = order_totals.get(
            item["order_id"], Decimal(0)
        ) + item["unit_price"] * item["quantity"]

    for order in data.orders:
        assert order["total_amount"] == order_totals[order["id"]]
        assert order["total_amount"] > 0


def test_dataset_is_identical_across_runs() -> None:
    first = build_dataset()
    second = build_dataset()

    assert first.customers == second.customers
    assert first.orders == second.orders
    assert first.order_items == second.order_items
    assert first.support_tickets == second.support_tickets


async def test_seeding_twice_is_idempotent(db_session: AsyncSession) -> None:
    before = await table_digests(db_session)

    await seed_database(db_session)

    assert await table_digests(db_session) == before

    counts = await db_session.scalar(
        text(
            "SELECT (SELECT count(*) FROM customers) || '/' || "
            "(SELECT count(*) FROM products) || '/' || "
            "(SELECT count(*) FROM orders) || '/' || "
            "(SELECT count(*) FROM support_tickets)"
        )
    )
    assert counts == "50/20/200/50"


async def test_reseeding_after_reset_reproduces_the_same_rows(
    db_session: AsyncSession,
) -> None:
    first = await table_digests(db_session)

    await reset_dataset(db_session)
    await db_session.commit()
    await seed_database(db_session)

    assert await table_digests(db_session) == first


async def test_seeded_rows_respect_referential_and_business_rules(
    db_session: AsyncSession,
) -> None:
    orphan_items = await db_session.scalar(
        text(
            "SELECT count(*) FROM order_items i "
            "LEFT JOIN orders o ON o.id = i.order_id "
            "LEFT JOIN products p ON p.id = i.product_id "
            "WHERE o.id IS NULL OR p.id IS NULL"
        )
    )
    assert orphan_items == 0

    orders_without_items = await db_session.scalar(
        text(
            "SELECT count(*) FROM orders o "
            "LEFT JOIN order_items i ON i.order_id = o.id WHERE i.id IS NULL"
        )
    )
    assert orders_without_items == 0

    mismatched_totals = await db_session.scalar(
        text(
            "SELECT count(*) FROM orders o JOIN ("
            "SELECT order_id, sum(quantity * unit_price) AS total "
            "FROM order_items GROUP BY order_id) i ON i.order_id = o.id "
            "WHERE o.total_amount <> i.total"
        )
    )
    assert mismatched_totals == 0

    orders_before_registration = await db_session.scalar(
        text(
            "SELECT count(*) FROM orders o JOIN customers c ON c.id = o.customer_id "
            "WHERE o.order_date::date < c.registration_date"
        )
    )
    assert orders_before_registration == 0

    revenue_orders = await db_session.scalar(
        text(
            "SELECT count(*) FROM orders WHERE status = ANY(:statuses)"
        ),
        {"statuses": [status.value for status in REVENUE_ORDER_STATUSES]},
    )
    assert revenue_orders is not None and revenue_orders > 100

    open_tickets = await db_session.scalar(
        text("SELECT count(*) FROM support_tickets WHERE status = ANY(:statuses)"),
        {"statuses": [status.value for status in OPEN_SUPPORT_STATUSES]},
    )
    assert open_tickets is not None and 0 < open_tickets < SUPPORT_TICKET_COUNT


async def test_new_rows_do_not_collide_with_seeded_ids(db_session: AsyncSession) -> None:
    """Seeding must advance the identity sequences, not leave them at 1."""
    new_id = await db_session.scalar(
        text(
            "INSERT INTO support_tickets (customer_id, subject, category, priority, status) "
            "VALUES (1, 'Sequence check', 'account', 'low', 'open') RETURNING id"
        )
    )
    await db_session.rollback()
    assert new_id is not None and new_id > SUPPORT_TICKET_COUNT
