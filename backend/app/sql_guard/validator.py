"""AST-level SQL policy enforcement.

Every statement the agent produces is parsed with SQLGlot and checked against
the approved catalogue before it is allowed anywhere near a database. The guard
is deliberately strict and fails closed: an unparseable or unfamiliar statement
is rejected rather than executed.

Enforced rules:

1. exactly one statement (``;`` stacking is rejected);
2. the statement must be a ``SELECT`` or a set operation over ``SELECT``s;
3. every referenced table must be approved, unqualified or in ``public``;
4. system catalogues, ``SELECT INTO`` and a denylist of side-effecting or
   filesystem functions are rejected;
5. a row limit is injected, so an unbounded query cannot flood the caller.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final, Literal

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ValidationStatus = Literal["valid", "rejected"]

DIALECT: Final = "postgres"

#: Functions that read files, sleep, signal other sessions or change settings.
#: They are legal in SQL but have no place in a read-only analytics query.
FORBIDDEN_FUNCTIONS: Final[frozenset[str]] = frozenset(
    {
        "dblink",
        "dblink_connect",
        "lo_export",
        "lo_import",
        "pg_cancel_backend",
        "pg_ls_dir",
        "pg_read_binary_file",
        "pg_read_file",
        "pg_reload_conf",
        "pg_rotate_logfile",
        "pg_advisory_lock",
        "pg_advisory_unlock",
        "pg_notify",
        "pg_sleep",
        "pg_sleep_for",
        "pg_sleep_until",
        "pg_stat_file",
        "pg_terminate_backend",
        "pg_try_advisory_lock",
        "nextval",
        "set_config",
        "setval",
    }
)

#: Table name prefixes reserved for PostgreSQL internals.
SYSTEM_TABLE_PREFIXES: Final[tuple[str, ...]] = ("pg_", "information_schema", "pgagent")
SYSTEM_SCHEMAS: Final[frozenset[str]] = frozenset(
    {"pg_catalog", "information_schema", "pg_toast", "pg_temp"}
)

READ_ONLY_LITERAL: Final = "Only SELECT statements are allowed."


@dataclass(frozen=True, slots=True)
class SQLIssue:
    """One reason a statement was rejected, in a shape the UI can render."""

    code: str
    message: str


@dataclass(frozen=True, slots=True)
class ValidatedQuery:
    """A statement that passed every rule, ready for the read-only executor."""

    sql: str
    tables: tuple[str, ...]
    statement_type: str
    display_limit: int
    fetch_limit: int
    #: True when the guard injected the limit rather than the model writing it.
    limit_injected: bool


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """Outcome of validating one generated statement."""

    status: ValidationStatus
    statement_type: str | None = None
    tables: tuple[str, ...] = ()
    query: ValidatedQuery | None = None
    issues: tuple[SQLIssue, ...] = field(default_factory=tuple)

    @property
    def is_valid(self) -> bool:
        return self.status == "valid"

    @property
    def normalized_sql(self) -> str | None:
        return self.query.sql if self.query else None


class SQLGuard:
    """Validate generated SQL against the approved catalogue."""

    def __init__(
        self,
        *,
        allowed_tables: frozenset[str],
        default_row_limit: int = 100,
        max_row_limit: int = 200,
    ) -> None:
        if default_row_limit < 1 or max_row_limit < default_row_limit:
            raise ValueError("row limits must satisfy 1 <= default_row_limit <= max_row_limit")
        self._allowed_tables = frozenset(name.lower() for name in allowed_tables)
        self._default_row_limit = default_row_limit
        self._max_row_limit = max_row_limit

    # -- public API ---------------------------------------------------------
    def validate(self, sql: str) -> ValidationResult:
        """Parse and inspect ``sql``. Never raises for bad input."""
        statement = sql.strip()
        if not statement:
            return self._reject("empty_statement", "The model returned an empty statement.")

        try:
            parsed = [node for node in sqlglot.parse(statement, read=DIALECT) if node is not None]
        except ParseError as exc:
            detail = exc.errors[0].get("description") if exc.errors else str(exc)
            return self._reject("syntax_error", f"The statement is not valid PostgreSQL: {detail}")

        if not parsed:
            return self._reject("empty_statement", "The model returned an empty statement.")
        if len(parsed) > 1:
            return self._reject(
                "multiple_statements",
                "Only one SQL statement per request is allowed; statement stacking is rejected.",
            )

        expression = parsed[0]
        if not isinstance(expression, (exp.Select, exp.SetOperation)):
            code = "forbidden_statement" if _is_write_statement(expression) else "not_a_select"
            return self._reject(code, READ_ONLY_LITERAL)

        statement_type = "SELECT" if isinstance(expression, exp.Select) else "UNION"

        if expression.args.get("into") is not None:
            return self._reject("into_clause", "SELECT INTO is rejected: it writes a table.")

        if expression.args.get("locks"):
            return self._reject("locking_clause", "Row locking (FOR UPDATE) is not allowed.")

        cte_names = {cte.alias_or_name.lower() for cte in expression.find_all(exp.CTE)}

        tables: list[str] = []
        for table in expression.find_all(exp.Table):
            name = table.name.lower()
            schema = (table.db or "").lower()
            catalog = (table.catalog or "").lower()

            if catalog:
                return self._reject(
                    "unauthorized_schema",
                    f"Cross-database reference '{catalog}.{schema}.{name}' is not allowed.",
                )
            if schema in SYSTEM_SCHEMAS:
                return self._reject(
                    "system_catalog", f"System schema '{schema}' is not readable by the agent."
                )
            if schema and schema != "public":
                return self._reject(
                    "unauthorized_schema",
                    f"Schema '{schema}' is not approved; only the public schema is readable.",
                )
            if name.startswith(SYSTEM_TABLE_PREFIXES) or name in SYSTEM_SCHEMAS:
                return self._reject(
                    "system_catalog", f"Table '{name}' is a system object and is not readable."
                )
            if not schema and name in cte_names:
                continue
            if not name:
                # A set-returning function in FROM parses as a table with no name.
                return self._reject(
                    "forbidden_function",
                    "Table-valued functions are not allowed; query the approved tables instead.",
                )
            if name not in self._allowed_tables:
                return self._reject(
                    "unauthorized_table",
                    f"Table '{name}' is not part of the approved analytics schema.",
                )
            if name not in tables:
                tables.append(name)

        for function in expression.find_all(exp.Func):
            function_name = _function_name(function)
            if "." in function_name or function_name in FORBIDDEN_FUNCTIONS:
                return self._reject(
                    "forbidden_function",
                    f"Function '{function_name}' is not allowed in read-only analytics queries.",
                )
            if function_name.startswith("pg_"):
                return self._reject(
                    "forbidden_function",
                    f"System function '{function_name}' is not allowed.",
                )

        explicit_limit = _explicit_limit(expression)
        display_limit = self._default_row_limit
        if explicit_limit is not None:
            display_limit = min(explicit_limit, self._max_row_limit)
        # Fetch one extra row so truncation is reported instead of guessed.
        fetch_limit = (
            display_limit + 1
            if explicit_limit is None or explicit_limit >= self._max_row_limit
            else display_limit
        )

        limited = expression.limit(fetch_limit)
        query = ValidatedQuery(
            sql=limited.sql(dialect=DIALECT),
            tables=tuple(sorted(tables)),
            statement_type=statement_type,
            display_limit=display_limit,
            fetch_limit=fetch_limit,
            limit_injected=explicit_limit is None,
        )
        return ValidationResult(
            status="valid",
            statement_type=statement_type,
            tables=query.tables,
            query=query,
        )

    # -- internals ----------------------------------------------------------
    def _reject(self, code: str, message: str) -> ValidationResult:
        return ValidationResult(
            status="rejected", issues=(SQLIssue(code=code, message=message),)
        )


def _is_write_statement(expression: exp.Expr) -> bool:
    write_types = (
        exp.Alter,
        exp.Command,
        exp.Copy,
        exp.Create,
        exp.Delete,
        exp.Drop,
        exp.Insert,
        exp.Merge,
        exp.TruncateTable,
        exp.Update,
    )
    return isinstance(expression, write_types)


def _function_name(function: exp.Func) -> str:
    if isinstance(function, exp.Anonymous):
        return str(function.this).lower()
    return function.sql_name().lower()


def _explicit_limit(expression: exp.Select | exp.SetOperation) -> int | None:
    """Return the LIMIT the model wrote, if it is a plain integer literal."""
    limit = expression.args.get("limit")
    if limit is None:
        return None
    value = limit.args.get("expression")
    if isinstance(value, exp.Literal) and value.is_int:
        try:
            return int(str(value.this))
        except ValueError:  # pragma: no cover - is_int already guarantees this
            return None
    return None
