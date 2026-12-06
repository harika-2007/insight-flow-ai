"""Guarded execution of already-validated read-only statements.

Only :class:`~app.sql_guard.validator.ValidatedQuery` values are accepted, so a
caller cannot accidentally run an unvalidated string. Defence in depth on top of
the AST guard:

* the transaction is started ``READ ONLY``, so PostgreSQL itself refuses writes
  even if the validator were bypassed;
* ``statement_timeout`` is set per transaction from settings;
* the result set is already bounded by the guard's injected ``LIMIT``.

In production ``SQL_DATABASE_URL`` points at a role that only holds ``SELECT``
grants, which is the third independent layer.
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.errors import DatabaseUnavailableError, SQLExecutionError, SQLTimeoutError
from app.core.logging import get_logger
from app.sql_guard.validator import ValidatedQuery

logger = get_logger(__name__)

JsonValue = int | float | str | bool | None

_TIMEOUT_MARKERS: Final[tuple[str, ...]] = (
    "statement timeout",
    "canceling statement",
    "cancelling statement",
)


@dataclass(frozen=True, slots=True)
class ExecutionOutcome:
    """Rows and timing for one executed statement."""

    columns: tuple[str, ...]
    rows: tuple[tuple[JsonValue, ...], ...]
    row_count: int
    truncated: bool
    duration_ms: float


class ReadOnlyExecutor:
    """Run validated statements with a hard timeout and read-only transaction."""

    def __init__(self, engine: AsyncEngine, *, statement_timeout_ms: int) -> None:
        if statement_timeout_ms < 1:
            raise ValueError("statement_timeout_ms must be positive")
        self._engine = engine
        self._statement_timeout_ms = statement_timeout_ms

    async def execute(self, query: ValidatedQuery) -> ExecutionOutcome:
        """Execute ``query`` and return JSON-safe rows.

        Raises:
            SQLTimeoutError: the statement exceeded the configured timeout.
            SQLExecutionError: PostgreSQL rejected the statement.
            DatabaseUnavailableError: the connection could not be established.
        """
        timeout_ms = int(self._statement_timeout_ms)
        logger.info(
            "executing guarded sql",
            extra={
                "tables": list(query.tables),
                "fetch_limit": query.fetch_limit,
                "statement_timeout_ms": timeout_ms,
                # The statement is logged so a rejected or wrong answer can be
                # audited; it never contains parameter values from users.
                "sql": query.sql,
            },
        )

        started = time.perf_counter()
        try:
            async with self._engine.connect() as connection:
                async with connection.begin():
                    await connection.execute(text("SET TRANSACTION READ ONLY"))
                    await connection.execute(
                        text(f"SET LOCAL statement_timeout = {timeout_ms}")
                    )
                    result = await connection.execute(text(query.sql))
                    columns = tuple(str(name) for name in result.keys())
                    raw_rows = result.fetchall()
        except DBAPIError as exc:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            message = str(getattr(exc, "orig", exc))
            logger.warning(
                "guarded sql failed",
                extra={
                    "duration_ms": duration_ms,
                    "error": message,
                    "sql": query.sql,
                },
            )
            if any(marker in message.lower() for marker in _TIMEOUT_MARKERS):
                raise SQLTimeoutError(
                    f"The query exceeded the {timeout_ms} ms statement timeout."
                ) from exc
            raise SQLExecutionError(
                "The database rejected the generated query. Try rephrasing the question."
            ) from exc
        except OSError as exc:  # pragma: no cover - connection level failure
            raise DatabaseUnavailableError(
                "The read-only database connection could not be established."
            ) from exc

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        rows = [tuple(to_json_value(value) for value in row) for row in raw_rows]
        truncated = len(rows) > query.display_limit
        if truncated:
            rows = rows[: query.display_limit]

        return ExecutionOutcome(
            columns=columns,
            rows=tuple(rows),
            row_count=len(rows),
            truncated=truncated,
            duration_ms=duration_ms,
        )


def to_json_value(value: Any) -> JsonValue:
    """Convert one database value into something JSON can carry unchanged."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        # Keep exact fixed-point values instead of a binary float.
        return format(value, "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return base64.b64encode(bytes(value)).decode("ascii")
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, (list, tuple)):
        return ",".join(str(to_json_value(item)) for item in value)
    return str(value)
