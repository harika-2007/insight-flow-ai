"""Pagination helpers shared by the read repositories."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class PageWindow:
    """Resolved offset window for one page."""

    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


async def count_rows(session: AsyncSession, statement: Select[Any]) -> int:
    """Count the rows a filtered statement would return.

    The count runs on a subquery of the filtered select, so filters and joins
    are always reflected in ``total`` without duplicating the WHERE clause.
    """
    counted = select(func.count()).select_from(statement.order_by(None).subquery())
    return int(await session.scalar(counted) or 0)


async def fetch_page(
    session: AsyncSession,
    statement: Select[Any],
    window: PageWindow,
) -> tuple[Sequence[Any], int]:
    """Return one page of rows plus the total number of matching rows."""
    total = await count_rows(session, statement)
    page_statement = statement.offset(window.offset).limit(window.page_size)
    rows = (await session.scalars(page_statement)).all()
    return rows, total
