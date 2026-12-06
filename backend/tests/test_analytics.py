"""Analytics results must match an independent calculation over the dataset."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import build_dataset, reset_dataset
from app.models.enums import (
    OPEN_SUPPORT_STATUSES,
    REVENUE_ORDER_STATUSES,
    SupportStatus,
)

CENTS = Decimal("0.01")


def _revenue(order: dict[str, object]) -> bool:
    return order["status"] in REVENUE_ORDER_STATUSES


def _month_key(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m")


def _shift_month(key: str, delta: int) -> str:
    year, month = (int(part) for part in key.split("-"))
    index = year * 12 + (month - 1) + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def test_overview_matches_the_dataset(api_client: TestClient) -> None:
    data = build_dataset()
    paid_orders = [order for order in data.orders if _revenue(order)]
    expected_revenue = sum(
        (order["total_amount"] for order in paid_orders), Decimal(0)
    )
    expected_aov = (expected_revenue / len(paid_orders)).quantize(
        CENTS, rounding=ROUND_HALF_UP
    )

    body = api_client.get("/api/v1/analytics/overview", params={}).json()
    metrics = body["metrics"]

    assert body["company"] == "NovaMart"
    assert body["currency"] == "USD"
    assert Decimal(metrics["total_revenue"]) == expected_revenue
    assert metrics["paid_orders"] == len(paid_orders)
    assert metrics["total_orders"] == len(data.orders) == 200
    assert metrics["total_customers"] == len(data.customers) == 50
    assert metrics["total_products"] == len(data.products) == 20
    assert Decimal(metrics["average_order_value"]) == expected_aov
    assert metrics["total_support_tickets"] == 50
    assert metrics["open_support_tickets"] == sum(
        1 for row in data.support_tickets if row["status"] in OPEN_SUPPORT_STATUSES
    )

    assert sum(row["count"] for row in body["orders_by_status"]) == 200
    assert sum(row["count"] for row in body["support_tickets_by_status"]) == 50
    assert sum(
        1 for row in data.support_tickets if row["status"] is SupportStatus.open
    ) == next(
        (
            row["count"]
            for row in body["support_tickets_by_status"]
            if row["status"] == "open"
        ),
        0,
    )


def test_revenue_series_is_complete_and_matches_the_window(
    api_client: TestClient,
) -> None:
    data = build_dataset()
    months = 12
    latest = max(
        order["order_date"] for order in data.orders if _revenue(order)
    )
    end_key = _month_key(latest)
    start_key = _shift_month(end_key, 1 - months)
    expected = sum(
        (
            order["total_amount"]
            for order in data.orders
            if _revenue(order) and start_key <= _month_key(order["order_date"]) <= end_key
        ),
        Decimal(0),
    )

    body = api_client.get("/api/v1/analytics/revenue", params={"months": months}).json()

    assert body["window"] == {"start": start_key, "end": end_key}
    assert len(body["points"]) == months
    periods = [point["period"] for point in body["points"]]
    assert periods == [_shift_month(start_key, offset) for offset in range(months)]
    assert Decimal(body["total_revenue"]) == expected
    assert body["paid_orders"] == sum(point["orders"] for point in body["points"])
    assert Decimal(body["total_revenue"]) == sum(
        (Decimal(point["revenue"]) for point in body["points"]), Decimal(0)
    )
    for point in body["points"]:
        assert point["orders"] >= 0
        if point["orders"]:
            assert Decimal(point["average_order_value"]) > 0


def test_revenue_window_longer_than_the_dataset_includes_zero_months(
    api_client: TestClient,
) -> None:
    data = build_dataset()
    expected_total = sum(
        (order["total_amount"] for order in data.orders if _revenue(order)), Decimal(0)
    )

    body = api_client.get("/api/v1/analytics/revenue", params={"months": 24}).json()

    assert len(body["points"]) == 24
    assert sum(1 for point in body["points"] if point["orders"] == 0) >= 6
    assert Decimal(body["total_revenue"]) == expected_total


def test_top_products_match_item_level_sales(api_client: TestClient) -> None:
    data = build_dataset()
    paid_order_ids = {order["id"] for order in data.orders if _revenue(order)}
    revenue: dict[int, Decimal] = defaultdict(Decimal)
    units: dict[int, int] = defaultdict(int)
    for item in data.order_items:
        if item["order_id"] in paid_order_ids:
            revenue[item["product_id"]] += item["unit_price"] * item["quantity"]
            units[item["product_id"]] += item["quantity"]

    body = api_client.get(
        "/api/v1/analytics/top-products", params={"limit": 5}
    ).json()

    assert len(body["items"]) == 5
    assert Decimal(body["items"][0]["revenue"]) == max(revenue.values())
    assert body["items"][0]["units_sold"] == units[body["items"][0]["product_id"]]

    revenues = [Decimal(item["revenue"]) for item in body["items"]]
    assert revenues == sorted(revenues, reverse=True)

    category_total = sum(
        (Decimal(row["revenue"]) for row in body["by_category"]), Decimal(0)
    )
    assert category_total == sum(revenue.values(), Decimal(0))
    assert sum(row["units_sold"] for row in body["by_category"]) == sum(units.values())
    assert abs(sum(row["share"] for row in body["by_category"]) - 1) < 1e-3


def test_customer_segments_match_the_dataset(api_client: TestClient) -> None:
    data = build_dataset()
    paid_orders = [order for order in data.orders if _revenue(order)]
    segment_by_customer = {row["id"]: row["customer_segment"] for row in data.customers}
    expected_counts: dict[str, int] = defaultdict(int)
    for customer in data.customers:
        expected_counts[customer["customer_segment"].value] += 1
    expected_revenue: dict[str, Decimal] = defaultdict(Decimal)
    for order in paid_orders:
        segment = segment_by_customer[order["customer_id"]].value
        expected_revenue[segment] += order["total_amount"]

    body = api_client.get("/api/v1/analytics/customer-segments").json()

    assert body["total_customers"] == 50
    assert sum(row["customer_count"] for row in body["items"]) == 50
    assert {
        row["segment"]: row["customer_count"] for row in body["items"]
    } == dict(expected_counts)
    assert sum(
        (Decimal(row["revenue"]) for row in body["items"]), Decimal(0)
    ) == sum(expected_revenue.values(), Decimal(0))
    assert abs(sum(row["share"] for row in body["items"]) - 1) < 1e-3
    for row in body["items"]:
        assert Decimal(row["revenue"]) == expected_revenue[row["segment"]]
        assert abs(row["share"] - expected_counts[row["segment"]] / 50) < 1e-4


async def test_empty_dataset_returns_zeroed_analytics(
    api_client: TestClient, db_session: AsyncSession
) -> None:
    await reset_dataset(db_session)
    await db_session.commit()

    overview = api_client.get("/api/v1/analytics/overview").json()
    assert overview["metrics"]["total_revenue"] == "0.00"
    assert overview["metrics"]["average_order_value"] == "0.00"
    assert overview["metrics"]["total_orders"] == 0
    assert overview["latest_order"] is None
    assert overview["orders_by_status"] == []

    revenue = api_client.get("/api/v1/analytics/revenue").json()
    assert revenue["points"] == []
    assert revenue["window"] is None
    assert revenue["total_revenue"] == "0.00"

    segments = api_client.get("/api/v1/analytics/customer-segments").json()
    assert segments["items"] == []
    assert segments["total_customers"] == 0

    products = api_client.get("/api/v1/analytics/top-products").json()
    assert products["items"] == []
    assert products["by_category"] == []
