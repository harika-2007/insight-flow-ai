"""Reusable SQLAlchemy column helpers for the business models."""

from __future__ import annotations

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    """Return the stored string values (not the member names)."""
    return [member.value for member in enum_cls]


def enum_type(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Store a Python enum as ``VARCHAR`` + ``CHECK`` instead of a native enum.

    Native PostgreSQL enums cannot be altered inside a transaction without
    extra DDL, which makes later migrations fragile. A checked string column
    keeps invalid values out of the database while staying easy to evolve, and
    ``validate_strings`` turns a bad Python value into an immediate error.
    """
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        length=32,
        create_constraint=True,
        validate_strings=True,
        values_callable=_enum_values,
    )
