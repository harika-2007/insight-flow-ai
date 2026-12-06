"""ORM models.

Importing this package registers every table on ``Base.metadata``; Alembic's
environment imports it so autogenerate can see the complete schema.
"""

from __future__ import annotations

from app.models.customer import Customer
from app.models.enums import (
    OPEN_SUPPORT_STATUSES,
    REVENUE_ORDER_STATUSES,
    CustomerSegment,
    OrderStatus,
    SupportPriority,
    SupportStatus,
)
from app.models.knowledge import (
    ANSWER_STATUSES,
    DOCUMENT_STATUSES,
    KnowledgeDocument,
    KnowledgeQueryHistory,
)
from app.models.order import Order
from app.models.order_item import OrderItem
from app.models.product import Product
from app.models.sql_history import QUERY_STATUSES, SqlQueryHistory
from app.models.support_ticket import SupportTicket

__all__ = [
    "ANSWER_STATUSES",
    "DOCUMENT_STATUSES",
    "OPEN_SUPPORT_STATUSES",
    "QUERY_STATUSES",
    "REVENUE_ORDER_STATUSES",
    "Customer",
    "CustomerSegment",
    "KnowledgeDocument",
    "KnowledgeQueryHistory",
    "Order",
    "OrderItem",
    "OrderStatus",
    "Product",
    "SqlQueryHistory",
    "SupportPriority",
    "SupportStatus",
    "SupportTicket",
]
