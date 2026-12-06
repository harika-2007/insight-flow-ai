"""Domain vocabulary shared by ORM models, contracts and analytics.

Values are lowercase snake_case and are persisted verbatim by PostgreSQL (the
columns use a non-native ``VARCHAR`` + ``CHECK`` enum, see ``app.models.types``),
so stored data, API payloads and frontend types all use the same strings.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final


class CustomerSegment(StrEnum):
    """How a customer buys from Novamart."""

    consumer = "consumer"
    home_office = "home_office"
    small_business = "small_business"
    corporate = "corporate"


class OrderStatus(StrEnum):
    """Lifecycle of a customer order."""

    pending = "pending"
    paid = "paid"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"
    refunded = "refunded"


class SupportPriority(StrEnum):
    """Urgency assigned to a support ticket."""

    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class SupportStatus(StrEnum):
    """Workflow state of a support ticket."""

    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"


#: Orders that represent realised revenue. Pending orders have not been paid for
#: yet, and cancelled or refunded orders never count. Every revenue figure in the
#: API is derived from this set, so the rule is defined exactly once.
REVENUE_ORDER_STATUSES: Final = (
    OrderStatus.paid,
    OrderStatus.shipped,
    OrderStatus.delivered,
)

#: Support tickets that still require work from the support team.
OPEN_SUPPORT_STATUSES: Final = (SupportStatus.open, SupportStatus.in_progress)
