"""The v1 read endpoints must paginate, filter and fail in the documented way."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

from fastapi.testclient import TestClient

from app.db.seed import build_dataset
from app.models.enums import OrderStatus, SupportPriority, SupportStatus

MONEY = re.compile(r"^\d+\.\d{2}$")


def test_pagination_metadata(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/customers", params={"page": 2, "page_size": 10})

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 10
    assert body["pagination"] == {
        "page": 2,
        "page_size": 10,
        "total": 50,
        "pages": 5,
        "has_next": True,
        "has_previous": True,
    }


def test_last_page_has_no_next_page(api_client: TestClient) -> None:
    body = api_client.get("/api/v1/products", params={"page": 2, "page_size": 15}).json()

    assert len(body["items"]) == 5
    assert body["pagination"]["pages"] == 2
    assert body["pagination"]["has_next"] is False


def test_customers_filter_by_city_and_segment(api_client: TestClient) -> None:
    data = build_dataset()
    city = data.customers[0]["city"]
    expected_city = sum(1 for row in data.customers if row["city"] == city)

    by_city = api_client.get(
        "/api/v1/customers", params={"city": city, "page_size": 100}
    ).json()
    assert by_city["pagination"]["total"] == expected_city
    assert {row["city"] for row in by_city["items"]} == {city}

    corporate = api_client.get(
        "/api/v1/customers", params={"segment": "corporate", "page_size": 100}
    ).json()
    assert corporate["pagination"]["total"] == sum(
        1 for row in data.customers if row["customer_segment"].value == "corporate"
    )
    assert {row["customer_segment"] for row in corporate["items"]} == {"corporate"}


def test_customers_search_matches_email(api_client: TestClient) -> None:
    data = build_dataset()
    email = data.customers[7]["email"]

    body = api_client.get("/api/v1/customers", params={"search": email}).json()

    assert body["pagination"]["total"] == 1
    assert body["items"][0]["email"] == email


def test_customers_sort_in_both_directions(api_client: TestClient) -> None:
    ascending = api_client.get(
        "/api/v1/customers", params={"sort": "full_name", "order": "asc", "page_size": 100}
    ).json()["items"]
    descending = api_client.get(
        "/api/v1/customers", params={"sort": "full_name", "order": "desc", "page_size": 100}
    ).json()["items"]

    names = [row["full_name"] for row in ascending]
    assert names == sorted(names)
    assert [row["full_name"] for row in descending] == list(reversed(names))


def test_products_filter_by_category_price_and_stock(api_client: TestClient) -> None:
    data = build_dataset()

    electronics = api_client.get(
        "/api/v1/products", params={"category": "electronics", "page_size": 100}
    ).json()
    expected = sum(1 for row in data.products if row["category"] == "Electronics")
    assert electronics["pagination"]["total"] == expected
    assert {row["category"] for row in electronics["items"]} == {"Electronics"}

    priced = api_client.get(
        "/api/v1/products",
        params={"min_price": "100", "max_price": "200", "page_size": 100},
    ).json()
    assert priced["pagination"]["total"] == sum(
        1 for row in data.products if 100 <= row["unit_price"] <= 200
    )
    assert all(100 <= float(row["unit_price"]) <= 200 for row in priced["items"])

    in_stock = api_client.get(
        "/api/v1/products", params={"in_stock": "true", "page_size": 100}
    ).json()
    assert in_stock["pagination"]["total"] == sum(
        1 for row in data.products if row["stock_quantity"] > 0
    )
    assert all(row["stock_quantity"] > 0 for row in in_stock["items"])

    out_of_stock = api_client.get(
        "/api/v1/products", params={"in_stock": "false", "page_size": 100}
    ).json()
    assert out_of_stock["pagination"]["total"] >= 1
    assert all(row["stock_quantity"] == 0 for row in out_of_stock["items"])


def test_orders_filter_by_status_and_sort_by_amount(api_client: TestClient) -> None:
    data = build_dataset()
    expected = sum(1 for row in data.orders if row["status"] is OrderStatus.paid)

    body = api_client.get(
        "/api/v1/orders",
        params={"status": "paid", "sort": "total_amount", "order": "desc", "page_size": 100},
    ).json()

    assert body["pagination"]["total"] == expected
    assert {row["status"] for row in body["items"]} == {"paid"}
    amounts = [float(row["total_amount"]) for row in body["items"]]
    assert amounts == sorted(amounts, reverse=True)


def test_orders_filter_by_customer_and_date_range(api_client: TestClient) -> None:
    data = build_dataset()
    customer_id = data.orders[0]["customer_id"]
    expected_customer = sum(1 for row in data.orders if row["customer_id"] == customer_id)

    by_customer = api_client.get(
        "/api/v1/orders", params={"customer_id": customer_id, "page_size": 100}
    ).json()
    assert by_customer["pagination"]["total"] == expected_customer
    assert {row["customer_id"] for row in by_customer["items"]} == {customer_id}

    start, end = date(2026, 1, 1), date(2026, 3, 31)
    expected_range = sum(
        1 for row in data.orders if start <= row["order_date"].date() <= end
    )
    ranged = api_client.get(
        "/api/v1/orders",
        params={
            "date_from": start.isoformat(),
            "date_to": end.isoformat(),
            "page_size": 100,
        },
    ).json()

    assert ranged["pagination"]["total"] == expected_range
    for row in ranged["items"]:
        placed = datetime.fromisoformat(row["order_date"]).astimezone(UTC).date()
        assert start <= placed <= end


def test_support_tickets_filter_by_priority_status_and_search(
    api_client: TestClient,
) -> None:
    data = build_dataset()
    expected_urgent = sum(
        1 for row in data.support_tickets if row["priority"] is SupportPriority.urgent
    )

    urgent = api_client.get(
        "/api/v1/support-tickets",
        params={"priority": "urgent", "page_size": 100},
    ).json()
    assert urgent["pagination"]["total"] == expected_urgent
    assert {row["priority"] for row in urgent["items"]} == {"urgent"}

    expected_open = sum(
        1 for row in data.support_tickets if row["status"] is SupportStatus.open
    )
    opened = api_client.get(
        "/api/v1/support-tickets", params={"status": "open", "page_size": 100}
    ).json()
    assert opened["pagination"]["total"] == expected_open
    assert {row["status"] for row in opened["items"]} == {"open"}

    subject = data.support_tickets[0]["subject"].split(" — ")[0]
    searched = api_client.get(
        "/api/v1/support-tickets", params={"search": subject, "page_size": 100}
    ).json()
    assert searched["pagination"]["total"] >= 1
    assert all(subject.lower() in row["subject"].lower() for row in searched["items"])


def test_money_fields_are_fixed_point_strings(api_client: TestClient) -> None:
    product = api_client.get("/api/v1/products").json()["items"][0]
    order = api_client.get("/api/v1/orders").json()["items"][0]

    assert MONEY.match(product["unit_price"])
    assert MONEY.match(order["total_amount"])
    assert order["customer_name"]


def test_pagination_rejects_out_of_range_values(api_client: TestClient) -> None:
    for params in ({"page": 0}, {"page_size": 101}, {"page": "abc"}):
        response = api_client.get("/api/v1/customers", params=params)
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        assert error["request_id"]
        assert error["details"][0]["location"][0] == "query"


def test_invalid_filters_are_rejected(api_client: TestClient) -> None:
    cases = [
        ("/api/v1/customers", {"segment": "aliens"}),
        ("/api/v1/customers", {"sort": "password"}),
        ("/api/v1/products", {"min_price": "not-a-number"}),
        ("/api/v1/orders", {"status": "exploded"}),
        ("/api/v1/orders", {"date_from": "yesterday"}),
        ("/api/v1/support-tickets", {"priority": "whenever"}),
        ("/api/v1/analytics/revenue", {"months": 0}),
        ("/api/v1/analytics/top-products", {"limit": 500}),
    ]
    for path, params in cases:
        response = api_client.get(path, params=params)
        assert response.status_code == 422, (path, params, response.text)
        assert response.json()["error"]["code"] == "validation_error"


def test_unknown_v1_route_uses_the_error_envelope(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_read_endpoint_without_a_database_reports_503(client: TestClient) -> None:
    response = client.get("/api/v1/customers")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "database_unavailable"
    assert error["request_id"]


def test_openapi_documents_every_v1_route(api_client: TestClient) -> None:
    schema = api_client.get("/api/openapi.json").json()
    paths = set(schema["paths"])

    assert {
        "/api/v1/analytics/overview",
        "/api/v1/analytics/revenue",
        "/api/v1/analytics/top-products",
        "/api/v1/analytics/customer-segments",
        "/api/v1/customers",
        "/api/v1/products",
        "/api/v1/orders",
        "/api/v1/support-tickets",
    } <= paths
