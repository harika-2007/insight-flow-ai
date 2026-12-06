"""Tests for the read-only SQL guard and the approved catalogue.

These run without a database: the guard is pure AST inspection, which is exactly
the property that makes it testable and predictable.
"""

from __future__ import annotations

import pytest

import app.models  # noqa: F401  (registers the ORM tables on Base.metadata)
from app.db.base import Base
from app.sql_guard.catalog import (
    APPROVED_TABLE_NAMES,
    RELATIONSHIPS,
    TABLES,
    render_schema_context,
    select_relevant_tables,
)
from app.sql_guard.validator import SQLGuard

GUARD = SQLGuard(allowed_tables=APPROVED_TABLE_NAMES, default_row_limit=100, max_row_limit=200)


def _guard() -> SQLGuard:
    return SQLGuard(
        allowed_tables=APPROVED_TABLE_NAMES, default_row_limit=100, max_row_limit=200
    )


def issue_codes(sql: str) -> list[str]:
    return [issue.code for issue in _guard().validate(sql).issues]


# --- catalogue integrity ---------------------------------------------------


def test_every_approved_table_exists_on_the_orm_models() -> None:
    known = set(Base.metadata.tables)
    for table in TABLES:
        assert table.name in known, f"{table.name} is not a real table"


def test_approved_columns_match_the_orm_definitions() -> None:
    for table in TABLES:
        model_table = Base.metadata.tables[table.name]
        assert set(table.column_names()) == set(model_table.columns.keys()), table.name
        assert list(table.primary_key) == [c.name for c in model_table.primary_key.columns]


def test_internal_tables_are_not_approved() -> None:
    # The query history table holds questions and SQL; the agent must not read it.
    assert "sql_query_history" in Base.metadata.tables
    assert "sql_query_history" not in APPROVED_TABLE_NAMES
    assert issue_codes("SELECT * FROM sql_query_history") == ["unauthorized_table"]


def test_relationships_point_at_real_columns() -> None:
    for relationship in RELATIONSHIPS:
        source = Base.metadata.tables[relationship.table]
        target = Base.metadata.tables[relationship.references_table]
        assert relationship.column in source.columns
        assert relationship.references_column in target.columns


def test_schema_context_only_mentions_approved_tables() -> None:
    context = render_schema_context()
    for table in TABLES:
        assert table.name in context
    assert "sql_query_history" not in context
    assert "DATABASE_URL" not in context


def test_relevant_tables_follow_the_question() -> None:
    assert "support_tickets" in select_relevant_tables("How many urgent support tickets?")
    assert "orders" in select_relevant_tables("What was revenue last month?")
    # Unrecognised questions still receive the full approved schema.
    assert select_relevant_tables("Tell me something") == [table.name for table in TABLES]


# --- accepted statements ---------------------------------------------------


def test_valid_select_is_accepted_and_limited() -> None:
    result = _guard().validate(
        "SELECT status, SUM(total_amount) AS revenue FROM orders GROUP BY status"
    )
    assert result.status == "valid"
    assert result.query is not None
    assert result.query.tables == ("orders",)
    # One extra row is fetched so truncation is reported, not guessed.
    assert result.query.display_limit == 100
    assert result.query.fetch_limit == 101
    assert result.query.sql.endswith("LIMIT 101")


def test_explicit_small_limit_is_preserved() -> None:
    result = _guard().validate("SELECT id, total_amount FROM orders LIMIT 5")
    assert result.query is not None
    assert (result.query.display_limit, result.query.fetch_limit) == (5, 5)
    assert result.query.limit_injected is False


def test_oversized_limit_is_clamped_to_the_maximum() -> None:
    result = _guard().validate("SELECT id FROM orders LIMIT 5000")
    assert result.query is not None
    assert (result.query.display_limit, result.query.fetch_limit) == (200, 201)


def test_join_and_cte_are_accepted() -> None:
    cte = _guard().validate(
        "WITH paid AS (SELECT customer_id, total_amount FROM orders WHERE status = 'paid') "
        "SELECT c.full_name, SUM(p.total_amount) AS revenue "
        "FROM paid p JOIN customers c ON c.id = p.customer_id GROUP BY c.full_name"
    )
    assert cte.status == "valid"
    assert cte.query is not None
    assert cte.query.tables == ("customers", "orders")


def test_union_of_approved_tables_is_accepted() -> None:
    result = _guard().validate(
        "SELECT id FROM orders UNION SELECT id FROM support_tickets"
    )
    assert result.status == "valid"
    assert result.query is not None
    assert result.query.statement_type == "UNION"


# --- rejected statements ---------------------------------------------------

DESTRUCTIVE = [
    ("INSERT INTO customers (full_name) VALUES ('x')", "forbidden_statement"),
    ("UPDATE orders SET status = 'paid'", "forbidden_statement"),
    ("DELETE FROM orders", "forbidden_statement"),
    ("DROP TABLE customers", "forbidden_statement"),
    ("ALTER TABLE orders ADD COLUMN note text", "forbidden_statement"),
    ("CREATE TABLE leak AS SELECT * FROM orders", "forbidden_statement"),
    ("TRUNCATE TABLE orders", "forbidden_statement"),
    ("MERGE INTO orders AS o USING orders AS s ON o.id = s.id WHEN MATCHED THEN DO NOTHING",
     "forbidden_statement"),
    ("VALUES (1, 2)", "not_a_select"),
    ("EXPLAIN SELECT * FROM orders", "forbidden_statement"),
    ("COPY orders TO '/tmp/orders.csv'", "forbidden_statement"),
]


@pytest.mark.parametrize(("sql", "code"), DESTRUCTIVE)
def test_destructive_statements_are_rejected(sql: str, code: str) -> None:
    result = _guard().validate(sql)
    assert result.status == "rejected"
    assert result.query is None
    assert issue_codes(sql) == [code]


def test_multiple_statements_are_rejected() -> None:
    assert issue_codes("SELECT 1; SELECT 2") == ["multiple_statements"]
    assert issue_codes("SELECT * FROM orders; DROP TABLE orders") == ["multiple_statements"]


UNAUTHORIZED = [
    ("SELECT * FROM employees", "unauthorized_table"),
    ("SELECT * FROM public.employees", "unauthorized_table"),
    ("SELECT * FROM internal.payroll", "unauthorized_schema"),
    ("SELECT * FROM otherdb.public.orders", "unauthorized_schema"),
    ("SELECT * FROM pg_catalog.pg_class", "system_catalog"),
    ("SELECT * FROM pg_stat_activity", "system_catalog"),
    ("SELECT * FROM information_schema.tables", "system_catalog"),
]


@pytest.mark.parametrize(("sql", "code"), UNAUTHORIZED)
def test_unauthorized_tables_and_schemas_are_rejected(sql: str, code: str) -> None:
    assert issue_codes(sql) == [code]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT pg_sleep(5)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT nextval('orders_id_seq')",
        "SELECT set_config('statement_timeout', '0', false)",
    ],
)
def test_dangerous_functions_are_rejected(sql: str) -> None:
    assert issue_codes(sql) == ["forbidden_function"]


def test_table_valued_functions_are_rejected() -> None:
    assert issue_codes("SELECT * FROM generate_series(1, 10)") == ["forbidden_function"]


def test_select_into_is_rejected() -> None:
    assert issue_codes("SELECT * INTO orders_backup FROM orders") == ["into_clause"]


def test_row_locking_is_rejected() -> None:
    assert issue_codes("SELECT * FROM orders FOR UPDATE") == ["locking_clause"]


def test_empty_and_broken_statements_are_rejected() -> None:
    assert issue_codes("   ") == ["empty_statement"]
    assert issue_codes("SELECT * FROM") == ["syntax_error"]


def test_rejection_explains_itself() -> None:
    result = _guard().validate("SELECT * FROM payroll")
    assert result.issues
    assert "payroll" in result.issues[0].message
