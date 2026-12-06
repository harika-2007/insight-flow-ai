"""The approved database catalogue.

This module is the single source of truth for what the SQL agent is allowed to
touch. It feeds two things that must never disagree:

* the allowlist enforced by :mod:`app.sql_guard.validator`, and
* the schema context given to the language model.

Tables that are not declared here do not exist as far as the agent is
concerned. The ORM models are the physical truth; ``tests/test_sql_guard.py``
asserts that every approved column exists on the matching model, so the
catalogue cannot silently drift from the schema.

Only approved metadata is ever rendered into a prompt: no credentials, no
connection strings, no internal bookkeeping tables.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final


@dataclass(frozen=True, slots=True)
class ColumnSpec:
    """One approved column."""

    name: str
    type: str
    description: str


@dataclass(frozen=True, slots=True)
class TableSpec:
    """One approved table with the semantic hints the model needs."""

    name: str
    description: str
    primary_key: tuple[str, ...]
    columns: tuple[ColumnSpec, ...] = field(default_factory=tuple)
    #: Words that make this table relevant to a business question.
    keywords: tuple[str, ...] = field(default_factory=tuple)

    def column_names(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns)


@dataclass(frozen=True, slots=True)
class RelationshipSpec:
    """A foreign-key relationship the model may join on."""

    table: str
    column: str
    references_table: str
    references_column: str
    description: str


TABLES: Final[tuple[TableSpec, ...]] = (
    TableSpec(
        name="customers",
        description="One row per customer of NovaMart.",
        primary_key=("id",),
        keywords=(
            "customer",
            "customers",
            "buyer",
            "segment",
            "city",
            "email",
            "signup",
            "registration",
        ),
        columns=(
            ColumnSpec("id", "integer", "Surrogate primary key."),
            ColumnSpec("full_name", "text", "Customer display name."),
            ColumnSpec("email", "text", "Unique email address."),
            ColumnSpec("city", "text", "City of record."),
            ColumnSpec("registration_date", "date", "Date the customer signed up."),
            ColumnSpec(
                "customer_segment",
                "text",
                "One of consumer, home_office, small_business, corporate.",
            ),
            ColumnSpec("created_at", "timestamptz", "Row insertion timestamp (UTC)."),
        ),
    ),
    TableSpec(
        name="products",
        description="The product catalogue, including current list prices.",
        primary_key=("id",),
        keywords=("product", "products", "catalogue", "catalog", "category", "stock", "price"),
        columns=(
            ColumnSpec("id", "integer", "Surrogate primary key."),
            ColumnSpec("name", "text", "Product name."),
            ColumnSpec("category", "text", "Product category (Electronics, Office, ...)."),
            ColumnSpec("description", "text", "Marketing description."),
            ColumnSpec("unit_price", "numeric(10,2)", "Current list price, not the price paid."),
            ColumnSpec("stock_quantity", "integer", "Units currently on hand."),
            ColumnSpec("created_at", "timestamptz", "Row insertion timestamp (UTC)."),
        ),
    ),
    TableSpec(
        name="orders",
        description=(
            "One row per order. total_amount is the order-level truth for revenue."
        ),
        primary_key=("id",),
        keywords=(
            "order",
            "orders",
            "revenue",
            "sales",
            "sale",
            "aov",
            "basket",
            "spend",
            "turnover",
            "month",
        ),
        columns=(
            ColumnSpec("id", "integer", "Surrogate primary key."),
            ColumnSpec("customer_id", "integer", "FK to customers.id."),
            ColumnSpec("order_date", "timestamptz", "When the order was placed (UTC)."),
            ColumnSpec(
                "status",
                "text",
                "pending, paid, shipped, delivered, cancelled or refunded.",
            ),
            ColumnSpec(
                "total_amount",
                "numeric(12,2)",
                "Order total in the reporting currency. Use this for revenue.",
            ),
            ColumnSpec("created_at", "timestamptz", "Row insertion timestamp (UTC)."),
        ),
    ),
    TableSpec(
        name="order_items",
        description="One row per product line inside an order.",
        primary_key=("id",),
        keywords=(
            "item",
            "items",
            "line",
            "units",
            "quantity",
            "product",
            "products",
            "bestseller",
            "bestsellers",
            "sold",
        ),
        columns=(
            ColumnSpec("id", "integer", "Surrogate primary key."),
            ColumnSpec("order_id", "integer", "FK to orders.id."),
            ColumnSpec("product_id", "integer", "FK to products.id."),
            ColumnSpec("quantity", "integer", "Units purchased on this line."),
            ColumnSpec(
                "unit_price",
                "numeric(10,2)",
                "Price actually charged at purchase time.",
            ),
        ),
    ),
    TableSpec(
        name="support_tickets",
        description="Customer support requests and their workflow state.",
        primary_key=("id",),
        keywords=(
            "ticket",
            "tickets",
            "support",
            "issue",
            "issues",
            "complaint",
            "priority",
            "queue",
            "resolved",
        ),
        columns=(
            ColumnSpec("id", "integer", "Surrogate primary key."),
            ColumnSpec("customer_id", "integer", "FK to customers.id."),
            ColumnSpec("subject", "text", "Short ticket subject."),
            ColumnSpec("category", "text", "Ticket category."),
            ColumnSpec("priority", "text", "low, medium, high or urgent."),
            ColumnSpec("status", "text", "open, in_progress, resolved or closed."),
            ColumnSpec("created_at", "timestamptz", "When the ticket was opened (UTC)."),
        ),
    ),
)

RELATIONSHIPS: Final[tuple[RelationshipSpec, ...]] = (
    RelationshipSpec(
        "orders",
        "customer_id",
        "customers",
        "id",
        "Each order belongs to exactly one customer.",
    ),
    RelationshipSpec(
        "order_items",
        "order_id",
        "orders",
        "id",
        "Each line belongs to exactly one order.",
    ),
    RelationshipSpec(
        "order_items",
        "product_id",
        "products",
        "id",
        "Each line references exactly one product.",
    ),
    RelationshipSpec(
        "support_tickets",
        "customer_id",
        "customers",
        "id",
        "Each ticket is raised by exactly one customer.",
    ),
)

#: SQL and reporting rules that must hold for every generated statement.
BUSINESS_RULES: Final[tuple[str, ...]] = (
    "Revenue is SUM(orders.total_amount) restricted to orders with status "
    "paid, shipped or delivered. Pending, cancelled and refunded orders never count.",
    "Never join order_items to an order-level revenue aggregate: that would count "
    "an order once per line. Line-level revenue is quantity * order_items.unit_price.",
    "Open support work means status IN ('open', 'in_progress').",
    "Timestamps are stored in UTC; group by month with date_trunc('month', <timestamptz>).",
    "order_items.unit_price is the price charged at purchase time; "
    "products.unit_price is only the current list price.",
)

APPROVED_TABLE_NAMES: Final[frozenset[str]] = frozenset(table.name for table in TABLES)

_TABLES_BY_NAME: Final[dict[str, TableSpec]] = {table.name: table for table in TABLES}


def table_spec(name: str) -> TableSpec | None:
    """Return the approved definition for ``name`` (case-insensitive)."""
    return _TABLES_BY_NAME.get(name.lower())


def select_relevant_tables(question: str) -> list[str]:
    """Pick the tables worth showing the model for ``question``.

    Matching is deterministic keyword overlap, not similarity: the same question
    always retrieves the same schema. When nothing matches, every approved table
    is returned so the model still has the full picture instead of guessing.
    """
    lowered = question.lower()
    scored: list[tuple[int, int, str]] = []
    for position, table in enumerate(TABLES):
        score = sum(1 for keyword in table.keywords if keyword in lowered)
        scored.append((-score, position, table.name))
    scored.sort()
    selected = [name for score, _, name in scored if score < 0]
    if len(selected) < 2:
        return [table.name for table in TABLES]
    return selected


def render_schema_context(tables: list[str] | None = None) -> str:
    """Render approved DDL-ish context for the prompt.

    Only names, types, descriptions and relationships reach the model: no real
    DDL, no privileges, no connection details.
    """
    chosen = [table for table in TABLES if tables is None or table.name in set(tables)]
    if not chosen:
        chosen = list(TABLES)

    lines: list[str] = ["Tables (PostgreSQL, schema public):"]
    for table in chosen:
        lines.append(f"\n{table.name} -- {table.description}")
        for column in table.columns:
            lines.append(f"  {column.name} {column.type} -- {column.description}")
        if table.primary_key:
            lines.append(f"  PRIMARY KEY ({', '.join(table.primary_key)})")

    lines.append("\nRelationships:")
    chosen_names = {table.name for table in chosen}
    for relationship in RELATIONSHIPS:
        if relationship.table in chosen_names and relationship.references_table in chosen_names:
            lines.append(
                f"  {relationship.table}.{relationship.column} -> "
                f"{relationship.references_table}.{relationship.references_column} "
                f"({relationship.description})"
            )

    lines.append("\nBusiness rules:")
    lines.extend(f"  - {rule}" for rule in BUSINESS_RULES)
    return "\n".join(lines)
