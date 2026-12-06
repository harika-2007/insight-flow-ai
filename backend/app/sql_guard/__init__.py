"""Read-only SQL path: approved catalogue, AST guard and guarded execution.

Nothing in this package accepts SQL from a caller without validating it first.
The three modules are deliberately separate so that the allowlist (catalogue),
the policy (validator) and the database access (executor) can be tested alone.
"""

from __future__ import annotations

from app.sql_guard.catalog import (
    APPROVED_TABLE_NAMES,
    BUSINESS_RULES,
    RELATIONSHIPS,
    TABLES,
    render_schema_context,
    select_relevant_tables,
)
from app.sql_guard.executor import ExecutionOutcome, ReadOnlyExecutor
from app.sql_guard.validator import SQLGuard, ValidatedQuery, ValidationResult

__all__ = [
    "APPROVED_TABLE_NAMES",
    "BUSINESS_RULES",
    "RELATIONSHIPS",
    "TABLES",
    "ExecutionOutcome",
    "ReadOnlyExecutor",
    "SQLGuard",
    "ValidatedQuery",
    "ValidationResult",
    "render_schema_context",
    "select_relevant_tables",
]
