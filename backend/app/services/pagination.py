"""Turn a page of rows into the documented pagination envelope."""

from __future__ import annotations

from math import ceil
from typing import TypeVar

from app.schemas.common import Page, PageMeta

ItemT = TypeVar("ItemT")


def build_page(items: list[ItemT], *, page: int, page_size: int, total: int) -> Page[ItemT]:
    pages = ceil(total / page_size) if total else 0
    return Page[ItemT](
        items=items,
        pagination=PageMeta(
            page=page,
            page_size=page_size,
            total=total,
            pages=pages,
            has_next=page < pages,
            has_previous=page > 1 and total > 0,
        ),
    )
