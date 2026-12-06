"""Analytics use cases.

Business rules live here, not in SQL strings: which order states count as
revenue, how averages are rounded, how a share is computed and how the monthly
series is filled so a chart never has missing months.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import COMPANY_NAME
from app.models.enums import CustomerSegment
from app.repositories import analytics as analytics_repo
from app.schemas.analytics import (
    CategoryRevenue,
    CustomerSegmentsResponse,
    OrderStatusCount,
    OverviewMetrics,
    OverviewResponse,
    ProductSales,
    RevenuePoint,
    RevenueResponse,
    RevenueWindow,
    SegmentBreakdown,
    TicketStatusCount,
    TopProductsResponse,
)

_CENTS = Decimal("0.01")

#: Stable display order for segments; the query returns them by size.
_SEGMENT_ORDER: tuple[CustomerSegment, ...] = (
    CustomerSegment.consumer,
    CustomerSegment.home_office,
    CustomerSegment.small_business,
    CustomerSegment.corporate,
)


def _money(value: Decimal | None) -> Decimal:
    return Decimal(value or 0).quantize(_CENTS, rounding=ROUND_HALF_UP)


def _average(numerator: Decimal, denominator: int) -> Decimal:
    if denominator <= 0:
        return _money(Decimal(0))
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        _CENTS, rounding=ROUND_HALF_UP
    )


def _share(part: Decimal | int, total: Decimal | int) -> float:
    if not total:
        return 0.0
    return float(
        (Decimal(part) / Decimal(total)).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
    )


def _month_start_utc(value: datetime) -> datetime:
    moment = value if value.tzinfo else value.replace(tzinfo=UTC)
    return moment.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _add_months(value: datetime, months: int) -> datetime:
    index = value.year * 12 + (value.month - 1) + months
    return value.replace(year=index // 12, month=index % 12 + 1)


async def overview(session: AsyncSession, *, currency: str) -> OverviewResponse:
    totals = await analytics_repo.overview_totals(session)
    orders_by_status = await analytics_repo.order_status_counts(session)
    tickets_by_status = await analytics_repo.ticket_status_counts(session)
    latest = await analytics_repo.latest_order_date(session)

    return OverviewResponse(
        company=COMPANY_NAME,
        currency=currency,
        latest_order=latest,
        metrics=OverviewMetrics(
            total_revenue=_money(totals.total_revenue),
            paid_orders=totals.paid_orders,
            total_orders=totals.total_orders,
            total_customers=totals.total_customers,
            total_products=totals.total_products,
            average_order_value=_average(totals.total_revenue, totals.paid_orders),
            revenue_per_customer=_average(totals.total_revenue, totals.total_customers),
            total_support_tickets=totals.total_tickets,
            open_support_tickets=totals.open_tickets,
        ),
        orders_by_status=[
            OrderStatusCount(status=row.status, count=row.count)
            for row in orders_by_status
        ],
        support_tickets_by_status=[
            TicketStatusCount(status=row.status, count=row.count)
            for row in tickets_by_status
        ],
    )


async def revenue(
    session: AsyncSession, *, months: int, currency: str
) -> RevenueResponse:
    """Monthly revenue trend, with zero-filled months for a continuous chart."""
    latest = await analytics_repo.latest_revenue_order_date(session)
    if latest is None:
        return RevenueResponse(
            currency=currency,
            window=None,
            points=[],
            total_revenue=_money(Decimal(0)),
            paid_orders=0,
        )

    end = _month_start_utc(latest)
    start = _add_months(end, 1 - months)
    rows = await analytics_repo.monthly_revenue(session, since=start)
    by_period = {row.period: row for row in rows}

    points: list[RevenuePoint] = []
    total = Decimal(0)
    paid_orders = 0
    for offset in range(months):
        period = _add_months(start, offset).strftime("%Y-%m")
        row = by_period.get(period)
        revenue_value = _money(row.revenue) if row else _money(Decimal(0))
        order_count = row.orders if row else 0
        total += revenue_value
        paid_orders += order_count
        points.append(
            RevenuePoint(
                period=period,
                revenue=revenue_value,
                orders=order_count,
                average_order_value=_average(revenue_value, order_count),
            )
        )

    return RevenueResponse(
        currency=currency,
        window=RevenueWindow(start=start.strftime("%Y-%m"), end=end.strftime("%Y-%m")),
        points=points,
        total_revenue=_money(total),
        paid_orders=paid_orders,
    )


async def top_products(
    session: AsyncSession, *, limit: int, currency: str
) -> TopProductsResponse:
    products = await analytics_repo.product_revenue(session, limit=limit)
    categories = await analytics_repo.category_revenue(session)
    category_total = sum((row.revenue for row in categories), Decimal(0))

    return TopProductsResponse(
        currency=currency,
        limit=limit,
        items=[
            ProductSales(
                product_id=row.product_id,
                name=row.name,
                category=row.category,
                units_sold=row.units,
                revenue=_money(row.revenue),
            )
            for row in products
        ],
        by_category=[
            CategoryRevenue(
                category=row.category,
                units_sold=row.units,
                revenue=_money(row.revenue),
                share=_share(row.revenue, category_total),
            )
            for row in categories
        ],
    )


async def customer_segments(
    session: AsyncSession, *, currency: str
) -> CustomerSegmentsResponse:
    counts = await analytics_repo.segment_customer_counts(session)
    revenue_rows = await analytics_repo.segment_revenue(session)
    revenue_by_segment = {row.segment: row.revenue for row in revenue_rows}
    total_customers = sum(row.customers for row in counts)

    order_index = {segment: position for position, segment in enumerate(_SEGMENT_ORDER)}
    ordered = sorted(
        counts, key=lambda row: (-row.customers, order_index.get(row.segment, 99))
    )

    return CustomerSegmentsResponse(
        currency=currency,
        total_customers=total_customers,
        items=[
            SegmentBreakdown(
                segment=row.segment,
                customer_count=row.customers,
                share=_share(row.customers, total_customers),
                revenue=_money(revenue_by_segment.get(row.segment, Decimal(0))),
                average_revenue_per_customer=_average(
                    revenue_by_segment.get(row.segment, Decimal(0)), row.customers
                ),
            )
            for row in ordered
        ],
    )

