"""Deterministic NovaMart demonstration dataset.

Everything here is fictional: names come from small pools, addresses use the
reserved ``novamart.example`` domain, and no field holds personal or sensitive
data. The generator is seeded with a fixed value, so the same rows (including
primary keys and order totals) are produced on every machine.

Seeding is idempotent: rows are upserted by primary key and ``created_at`` is
left untouched on conflict, so running the command twice changes nothing. It is
a development command (``python -m scripts.seed``), never part of application
startup.
"""

from __future__ import annotations

import calendar
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, TypeVar

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import COMPANY_EMAIL_DOMAIN
from app.models.customer import Customer
from app.models.enums import (
    CustomerSegment,
    OrderStatus,
    SupportPriority,
    SupportStatus,
)
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.product import Product
from app.models.support_ticket import SupportTicket

#: Fixed generator seed: changing it changes the dataset, so tests assert on it.
SEED = 20260601
CUSTOMER_COUNT = 50
PRODUCT_COUNT = 20
ORDER_COUNT = 200
SUPPORT_TICKET_COUNT = 50

DATASET_START = datetime(2025, 1, 1, tzinfo=UTC)
DATASET_END = datetime(2026, 6, 30, 23, 59, tzinfo=UTC)

CITIES: tuple[str, ...] = (
    "Austin",
    "Seattle",
    "Denver",
    "Chicago",
    "Boston",
    "Atlanta",
    "San Diego",
    "Minneapolis",
    "Raleigh",
    "Phoenix",
    "Columbus",
    "Nashville",
)

FIRST_NAMES: tuple[str, ...] = (
    "Amara",
    "Priya",
    "Jonas",
    "Leila",
    "Mateo",
    "Sofia",
    "Noah",
    "Yuki",
    "Elena",
    "Ravi",
    "Grace",
    "Tomas",
    "Aisha",
    "Felix",
    "Nadia",
    "Owen",
    "Ines",
    "Kai",
    "Maya",
    "Daniel",
)

LAST_NAMES: tuple[str, ...] = (
    "Okafor",
    "Nordstrom",
    "Alvarez",
    "Bennett",
    "Ferreira",
    "Haddad",
    "Iversen",
    "Kaur",
    "Lindqvist",
    "Moreau",
    "Nakamura",
    "Oyelaran",
    "Petrov",
    "Quintero",
    "Rossi",
    "Sato",
    "Thompson",
    "Varga",
    "Whitfield",
    "Zhou",
)

#: name, category, unit price, stock on hand, description
PRODUCT_CATALOG: tuple[tuple[str, str, str, int, str], ...] = (
    (
        "Aurora 14 Ultrabook",
        "Electronics",
        "1299.00",
        42,
        "14-inch aluminium laptop with a 20-hour battery for mobile knowledge work.",
    ),
    (
        "Pulse Wireless Earbuds",
        "Electronics",
        "129.00",
        180,
        "Active noise cancelling earbuds with a pocket charging case.",
    ),
    (
        "Nimbus Smart Speaker",
        "Electronics",
        "89.00",
        260,
        "Room-filling speaker with far-field microphones and multi-room audio.",
    ),
    (
        "Vista 27 Monitor",
        "Electronics",
        "349.00",
        64,
        "27-inch QHD display with USB-C power delivery and an ergonomic stand.",
    ),
    (
        "Trailcam Action Camera",
        "Electronics",
        "219.00",
        95,
        "Waterproof 4K action camera with stabilisation and a magnetic mount.",
    ),
    (
        "Copperline Pour-Over Kettle",
        "Home & Kitchen",
        "74.50",
        140,
        "Gooseneck kettle with a variable temperature dial for slow coffee.",
    ),
    (
        "Stoneware Dinner Set",
        "Home & Kitchen",
        "119.00",
        88,
        "Sixteen-piece reactive-glaze stoneware set, dishwasher safe.",
    ),
    (
        "Nordic Linen Throw",
        "Home & Kitchen",
        "58.00",
        210,
        "Stonewashed linen throw in a muted sand tone, 130 by 180 centimetres.",
    ),
    (
        "AeroAir Purifier",
        "Home & Kitchen",
        "239.00",
        73,
        "HEPA purifier rated for 60 square metres with a quiet night mode.",
    ),
    (
        "Barista Pro Grinder",
        "Home & Kitchen",
        "189.00",
        58,
        "Conical burr grinder with 40 stepped settings from espresso to French press.",
    ),
    (
        "Meridian Standing Desk",
        "Office",
        "549.00",
        36,
        "Height-adjustable oak veneer desk with dual motors and memory presets.",
    ),
    (
        "ErgoFlex Task Chair",
        "Office",
        "389.00",
        51,
        "Mesh-back task chair with adjustable lumbar support and 4D armrests.",
    ),
    (
        "Ledger Leather Notebook",
        "Office",
        "32.00",
        0,
        "A5 refillable notebook with a vegetable-tanned leather cover.",
    ),
    (
        "Ridgeline 3-Season Tent",
        "Outdoor",
        "289.00",
        44,
        "Two-person freestanding tent with a full-coverage rain fly.",
    ),
    (
        "Summit Trekking Poles",
        "Outdoor",
        "96.00",
        120,
        "Carbon-aluminium poles with quick-lock adjustment and cork grips.",
    ),
    (
        "Cascade Cooler 45L",
        "Outdoor",
        "214.00",
        12,
        "Rotomoulded cooler holding ice for five days in summer conditions.",
    ),
    (
        "Heritage Wool Overshirt",
        "Apparel",
        "148.00",
        96,
        "Brushed merino overshirt with patch pockets and a relaxed cut.",
    ),
    (
        "Trailrunner Socks",
        "Apparel",
        "24.00",
        340,
        "Three-pack of merino running socks with targeted cushioning.",
    ),
    (
        "Sable Massage Gun",
        "Wellness",
        "159.00",
        70,
        "Percussion massager with five heads and a six-hour battery.",
    ),
    (
        "Stillpoint Yoga Mat",
        "Wellness",
        "68.00",
        150,
        "Natural rubber mat with a grippy, moisture-resistant top layer.",
    ),
)

SEGMENT_WEIGHTS: tuple[tuple[CustomerSegment, int], ...] = (
    (CustomerSegment.consumer, 55),
    (CustomerSegment.home_office, 16),
    (CustomerSegment.small_business, 18),
    (CustomerSegment.corporate, 11),
)

ORDER_STATUS_WEIGHTS: tuple[tuple[OrderStatus, int], ...] = (
    (OrderStatus.paid, 34),
    (OrderStatus.shipped, 15),
    (OrderStatus.delivered, 33),
    (OrderStatus.pending, 5),
    (OrderStatus.cancelled, 7),
    (OrderStatus.refunded, 6),
)

PRIORITY_WEIGHTS: tuple[tuple[SupportPriority, int], ...] = (
    (SupportPriority.low, 20),
    (SupportPriority.medium, 45),
    (SupportPriority.high, 25),
    (SupportPriority.urgent, 10),
)

TICKET_STATUS_WEIGHTS: tuple[tuple[SupportStatus, int], ...] = (
    (SupportStatus.open, 28),
    (SupportStatus.in_progress, 22),
    (SupportStatus.resolved, 34),
    (SupportStatus.closed, 16),
)

#: category, subject template (a product name is appended for realism)
TICKET_TOPICS: tuple[tuple[str, str], ...] = (
    ("shipping", "Parcel marked delivered but never arrived"),
    ("shipping", "Delivery window changed three times"),
    ("returns", "Return label would not scan at the drop-off point"),
    ("returns", "Refund not received ten days after the return"),
    ("billing", "Charged twice for the same order"),
    ("billing", "Invoice does not match the order confirmation"),
    ("product_quality", "Unit arrived with a cracked housing"),
    ("product_quality", "Battery drains within two hours of a full charge"),
    ("account", "Cannot reset the password on my account"),
    ("account", "Need two customer accounts merged"),
    ("technical", "App will not pair with the device"),
    ("technical", "Firmware update stops at forty percent"),
)

_CENTS = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class NovaMartDataset:
    """In-memory form of the seed dataset, with explicit primary keys."""

    customers: list[dict[str, Any]]
    products: list[dict[str, Any]]
    orders: list[dict[str, Any]]
    order_items: list[dict[str, Any]]
    support_tickets: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class SeedResult:
    customers: int
    products: int
    orders: int
    order_items: int
    support_tickets: int


OptionT = TypeVar("OptionT")


def _pick(rng: random.Random, weighted: tuple[tuple[OptionT, int], ...]) -> OptionT:
    values = [value for value, _ in weighted]
    weights = [weight for _, weight in weighted]
    return rng.choices(values, weights=weights, k=1)[0]


def _months(start: date, end: date) -> list[date]:
    months: list[date] = []
    cursor = start.replace(day=1)
    while cursor <= end:
        months.append(cursor)
        cursor = date(cursor.year + (cursor.month // 12), cursor.month % 12 + 1, 1)
    return months


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENTS, rounding=ROUND_HALF_UP)


def _build_customers(rng: random.Random) -> list[dict[str, Any]]:
    firsts = rng.sample(FIRST_NAMES, len(FIRST_NAMES))
    lasts = rng.sample(LAST_NAMES, len(LAST_NAMES))
    rows: list[dict[str, Any]] = []
    for customer_id in range(1, CUSTOMER_COUNT + 1):
        first = firsts[(customer_id - 1) % len(firsts)]
        last = lasts[(customer_id * 7) % len(lasts)]
        rows.append(
            {
                "id": customer_id,
                "full_name": f"{first} {last}",
                "email": f"{first}.{last}.{customer_id}@{COMPANY_EMAIL_DOMAIN}".lower(),
                "city": rng.choice(CITIES),
                "registration_date": date(2024, 1, 5)
                + timedelta(days=rng.randint(0, 840)),
                "customer_segment": _pick(rng, SEGMENT_WEIGHTS),
            }
        )
    return rows


def _build_products() -> list[dict[str, Any]]:
    return [
        {
            "id": index,
            "name": name,
            "category": category,
            "description": description,
            "unit_price": Decimal(price),
            "stock_quantity": stock,
        }
        for index, (name, category, price, stock, description) in enumerate(
            PRODUCT_CATALOG, start=1
        )
    ]


def _build_orders(
    rng: random.Random,
    customers: list[dict[str, Any]],
    products: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    months = _months(date(2025, 1, 1), date(2026, 6, 1))
    per_month = [6] * len(months)
    # Mild growth plus a November/December peak, so the trend chart has shape.
    weights = [1.0 + 0.06 * position for position in range(len(months))]
    weights[-3] *= 2.0  # April 2026
    weights[-6] *= 2.6  # December 2025
    weights[-7] *= 2.2  # November 2025
    remaining = ORDER_COUNT - sum(per_month)
    for _ in range(remaining):
        per_month[rng.choices(range(len(months)), weights=weights, k=1)[0]] += 1

    moments: list[datetime] = []
    for position, month in enumerate(months):
        last_day = calendar.monthrange(month.year, month.month)[1]
        for _ in range(per_month[position]):
            moment = datetime(
                month.year,
                month.month,
                rng.randint(1, last_day),
                rng.randint(8, 21),
                rng.randint(0, 59),
                tzinfo=UTC,
            )
            moments.append(min(moment, DATASET_END))
    moments.sort()

    orders: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    item_id = 1
    for order_id, placed_at in enumerate(moments, start=1):
        eligible = [
            row for row in customers if row["registration_date"] <= placed_at.date()
        ]
        customer = rng.choice(eligible) if eligible else customers[0]
        line_count = rng.choices([1, 2, 3, 4], weights=[42, 33, 18, 7], k=1)[0]
        chosen = rng.sample(products, line_count)
        total = Decimal(0)
        for product in chosen:
            quantity = rng.choices([1, 2, 3, 4], weights=[50, 30, 15, 5], k=1)[0]
            unit_price = Decimal(product["unit_price"])
            total += unit_price * quantity
            items.append(
                {
                    "id": item_id,
                    "order_id": order_id,
                    "product_id": product["id"],
                    "quantity": quantity,
                    "unit_price": unit_price,
                }
            )
            item_id += 1
        orders.append(
            {
                "id": order_id,
                "customer_id": customer["id"],
                "order_date": placed_at,
                "status": _pick(rng, ORDER_STATUS_WEIGHTS),
                "total_amount": _money(total),
            }
        )

    return orders, items


def _build_support_tickets(
    rng: random.Random,
    customers: list[dict[str, Any]],
    products: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ticket_id in range(1, SUPPORT_TICKET_COUNT + 1):
        customer = customers[rng.randrange(len(customers))]
        category, template = TICKET_TOPICS[rng.randrange(len(TICKET_TOPICS))]
        product = products[rng.randrange(len(products))]
        opened = datetime(
            customer["registration_date"].year,
            customer["registration_date"].month,
            customer["registration_date"].day,
            rng.randint(9, 18),
            rng.randint(0, 59),
            tzinfo=UTC,
        ) + timedelta(days=rng.randint(7, 420), minutes=rng.randint(0, 600))
        rows.append(
            {
                "id": ticket_id,
                "customer_id": customer["id"],
                "subject": f"{template} — {product['name']}"[:200],
                "category": category,
                "priority": _pick(rng, PRIORITY_WEIGHTS),
                "status": _pick(rng, TICKET_STATUS_WEIGHTS),
                "created_at": min(opened, DATASET_END),
            }
        )
    return rows


def build_dataset() -> NovaMartDataset:
    """Generate the full dataset deterministically from :data:`SEED`."""
    rng = random.Random(SEED)
    customers = _build_customers(rng)
    products = _build_products()
    orders, order_items = _build_orders(rng, customers, products)
    support_tickets = _build_support_tickets(rng, customers, products)
    return NovaMartDataset(
        customers=customers,
        products=products,
        orders=orders,
        order_items=order_items,
        support_tickets=support_tickets,
    )


async def _upsert(
    session: AsyncSession, model: type[Any], rows: list[dict[str, Any]]
) -> None:
    """Insert rows, or update every mutable column when the id already exists."""
    if not rows:
        return
    table = model.__table__
    statement = pg_insert(table).values(rows)
    mutable = {
        column.name: statement.excluded[column.name]
        for column in table.columns
        # ``created_at`` records when the row first appeared; re-seeding must not
        # rewrite it or idempotency (and audit meaning) would be lost.
        if column.name not in {"id", "created_at"}
    }
    await session.execute(
        statement.on_conflict_do_update(index_elements=[table.c.id], set_=mutable)
    )


async def _reset_sequences(session: AsyncSession) -> None:
    """Move identity sequences past the seeded ids so new inserts cannot collide."""
    for table in ("customers", "products", "orders", "order_items", "support_tickets"):
        # Table names are module constants, never user input.
        await session.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
            )
        )


async def reset_dataset(session: AsyncSession) -> None:
    """Remove every seeded business row (development resets only)."""
    await session.execute(
        text(
            "TRUNCATE TABLE order_items, orders, support_tickets, customers, products "
            "RESTART IDENTITY CASCADE"
        )
    )


async def seed_database(
    session: AsyncSession, *, dataset: NovaMartDataset | None = None
) -> SeedResult:
    """Upsert the dataset and commit. Safe to run repeatedly."""
    data = dataset or build_dataset()
    await _upsert(session, Customer, data.customers)
    await _upsert(session, Product, data.products)
    await _upsert(session, Order, data.orders)
    await _upsert(session, OrderItem, data.order_items)
    await _upsert(session, SupportTicket, data.support_tickets)
    await _reset_sequences(session)
    await session.commit()
    return SeedResult(
        customers=len(data.customers),
        products=len(data.products),
        orders=len(data.orders),
        order_items=len(data.order_items),
        support_tickets=len(data.support_tickets),
    )
