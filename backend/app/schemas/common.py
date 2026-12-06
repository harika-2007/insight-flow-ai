"""Contracts shared by every read endpoint: pagination and money rendering."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, Field, PlainSerializer

SortOrder = Literal["asc", "desc"]

_CENTS = Decimal("0.01")


def serialize_money(value: Decimal) -> str:
    """Render money as a fixed-point string.

    Strings keep the exact value: JSON numbers would round-trip through a
    binary float in the browser and totals would stop matching to the cent.
    """
    quantized = Decimal(value).quantize(_CENTS, rounding=ROUND_HALF_UP)
    return format(quantized, "f")


Money = Annotated[
    Decimal,
    PlainSerializer(serialize_money, return_type=str, when_used="json"),
]


class PageMeta(BaseModel):
    """Pagination facts for one page of results."""

    page: int = Field(ge=1, description="1-based page number.")
    page_size: int = Field(ge=1, description="Maximum items per page.")
    total: int = Field(ge=0, description="Total matching rows across all pages.")
    pages: int = Field(ge=0, description="Number of pages for the current filter.")
    has_next: bool
    has_previous: bool


ItemT = TypeVar("ItemT")


class Page(BaseModel, Generic[ItemT]):
    """Uniform, offset-paginated collection response."""

    items: list[ItemT]
    pagination: PageMeta
