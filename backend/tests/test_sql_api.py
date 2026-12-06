"""End-to-end tests for ``/api/v1/sql``.

The workflow runs against the real seeded PostgreSQL database and the real
FastAPI app; only the language model is replaced by a scripted provider.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.ai.provider import LLMProvider
from app.api.deps import get_llm_provider
from app.core.config import Environment, Settings
from app.main import create_app
from tests.fakes import DEFAULT_SQL, ScriptedProvider

QUESTION = "How many orders do we have per status?"


def _use_provider(client: TestClient, provider: LLMProvider) -> None:
    client.app.dependency_overrides[get_llm_provider] = lambda: provider


def ask(client: TestClient, provider: LLMProvider, question: str = QUESTION):
    _use_provider(client, provider)
    try:
        return client.post("/api/v1/sql/ask", json={"question": question})
    finally:
        client.app.dependency_overrides.clear()


@contextmanager
def client_with(
    seeded_database: str, provider: LLMProvider, **overrides: object
) -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        environment=Environment.test,
        database_url=seeded_database,
        gemini_api_key=None,
        log_level="WARNING",
        **overrides,  # type: ignore[arg-type]
    )
    app = create_app(settings)
    app.dependency_overrides[get_llm_provider] = lambda: provider
    with TestClient(app) as test_client:
        yield test_client


# --- ask -------------------------------------------------------------------


def test_ask_returns_sql_rows_and_explanation(api_client: TestClient) -> None:
    response = ask(api_client, ScriptedProvider())
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["question"] == QUESTION
    assert body["intent"] == "data_question"
    assert body["status"] == "succeeded"
    assert body["validation"]["status"] == "valid"
    assert body["validation"]["statement_type"] == "SELECT"
    assert body["validation"]["tables"] == ["orders"]
    assert "--" not in body["sql"]
    assert body["sql"].startswith("SELECT status, COUNT(*)")

    result = body["result"]
    assert result is not None
    assert result["columns"] == ["status", "orders"]
    assert result["row_count"] == len(result["rows"]) > 0
    assert result["truncated"] is False
    # The seeded dataset has more than one order status.
    assert len(result["rows"]) > 1

    assert body["execution_duration_ms"] >= 0
    assert body["explanation"]
    assert body["chart"] == {"type": "bar", "x_axis": "status", "y_axis": ["orders"]}
    assert [step["node"] for step in body["trace"]] == [
        "classify_intent",
        "retrieve_schema",
        "generate_sql",
        "validate_sql",
        "execute_sql",
        "summarize_results",
    ]


def test_ask_reports_real_numbers_from_the_seeded_dataset(api_client: TestClient) -> None:
    provider = ScriptedProvider(
        {
            "generate_sql": [
                {
                    "sql": (
                        "SELECT ROUND(SUM(total_amount), 2) AS revenue FROM orders "
                        "WHERE status IN ('paid', 'shipped', 'delivered')"
                    ),
                    "reasoning": "Revenue follows the documented status rule.",
                }
            ],
            "summarize_results": [
                {"answer": "Revenue is reported for realised orders.", "chart_type": "table"}
            ],
        }
    )
    body = ask(api_client, provider).json()
    assert body["result"]["rows"] == [["139575.50"]]
    assert body["result"]["columns"] == ["revenue"]


def test_ask_marks_rejected_sql_without_executing_it(api_client: TestClient) -> None:
    provider = ScriptedProvider({"generate_sql": [{"sql": "DELETE FROM orders"}]})
    response = ask(api_client, provider)
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["status"] == "rejected"
    assert body["validation"]["status"] == "rejected"
    assert body["validation"]["issues"][0]["code"] == "forbidden_statement"
    assert body["result"] is None
    assert "SQL guard" in body["explanation"]
    # Both attempts were spent trying to repair it, and nothing ran.
    assert [step["node"] for step in body["trace"]].count("generate_sql") == 2
    assert "execute_sql" not in [step["node"] for step in body["trace"]]

    history = api_client.get("/api/v1/sql/history").json()
    assert history["items"][0]["status"] == "rejected"
    assert history["items"][0]["error_code"] == "forbidden_statement"


def test_ask_rejects_unauthorized_table(api_client: TestClient) -> None:
    provider = ScriptedProvider({"generate_sql": [{"sql": "SELECT * FROM payroll"}]})
    body = ask(api_client, provider).json()
    assert body["validation"]["issues"][0]["code"] == "unauthorized_table"


def test_ask_rejects_stacked_statements(api_client: TestClient) -> None:
    provider = ScriptedProvider(
        {"generate_sql": [{"sql": "SELECT * FROM orders; DROP TABLE orders"}]}
    )
    body = ask(api_client, provider).json()
    assert body["validation"]["issues"][0]["code"] == "multiple_statements"


def test_ask_handles_out_of_scope_questions(api_client: TestClient) -> None:
    provider = ScriptedProvider(
        {
            "classify_intent": [
                {"intent": "out_of_scope", "requires_sql": False, "reason": "Not a data question."}
            ]
        }
    )
    body = ask(api_client, provider, "Write me a poem about the sea").json()
    assert body["status"] == "out_of_scope"
    assert body["sql"] is None
    assert body["result"] is None
    assert body["explanation"] == "Not a data question."


def test_ask_returns_503_when_no_provider_is_configured(api_client: TestClient) -> None:
    """The app has no credential, so the feature refuses instead of answering."""
    response = api_client.post("/api/v1/sql/ask", json={"question": QUESTION})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "llm_not_configured"
    assert "GEMINI_API_KEY" in error["message"]


def test_ask_validates_the_question(api_client: TestClient) -> None:
    _use_provider(api_client, ScriptedProvider())
    try:
        response = api_client.post("/api/v1/sql/ask", json={"question": "hi"})
    finally:
        api_client.app.dependency_overrides.clear()
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- execution failures ----------------------------------------------------


def test_query_execution_errors_are_reported(seeded_database: str) -> None:
    provider = ScriptedProvider(
        {"generate_sql": [{"sql": "SELECT missing_column FROM orders"}]}
    )
    with client_with(seeded_database, provider) as client:
        response = client.post("/api/v1/sql/ask", json={"question": QUESTION})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "sql_execution_failed"
    assert "missing_column" not in error["message"]

    with client_with(seeded_database, provider) as client:
        history = client.get("/api/v1/sql/history").json()
    assert history["items"][0]["status"] == "failed"
    assert history["items"][0]["error_code"] == "sql_execution_failed"


def test_slow_query_hits_the_statement_timeout(seeded_database: str) -> None:
    # A four-way self join over the seeded orders table: hundreds of millions of
    # intermediate rows, so the 100 ms timeout must cancel it.
    provider = ScriptedProvider(
        {
            "generate_sql": [
                {
                    "sql": (
                        "SELECT count(*) AS rows_seen FROM orders o1 "
                        "CROSS JOIN orders o2 CROSS JOIN orders o3 CROSS JOIN orders o4"
                    )
                }
            ]
        }
    )
    with client_with(seeded_database, provider, sql_statement_timeout_ms=100) as client:
        response = client.post("/api/v1/sql/ask", json={"question": QUESTION})

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "sql_timeout"


# --- schema and history ----------------------------------------------------


def test_schema_endpoint_lists_approved_tables_and_limits(api_client: TestClient) -> None:
    body = api_client.get("/api/v1/sql/schema").json()
    names = [table["name"] for table in body["tables"]]
    assert names == [
        "customers",
        "products",
        "orders",
        "order_items",
        "support_tickets",
    ]
    assert "sql_query_history" not in names

    orders = next(table for table in body["tables"] if table["name"] == "orders")
    assert "total_amount" in [column["name"] for column in orders["columns"]]

    joins = {(row["table"], row["references_table"]) for row in body["relationships"]}
    assert ("orders", "customers") in joins
    assert ("order_items", "products") in joins

    limits = body["limits"]
    assert limits["dialect"] == "postgres"
    assert limits["default_row_limit"] == 100
    assert limits["max_rows"] == 200
    # Tests run without SQL_DATABASE_URL, so the app connection is used.
    assert limits["read_only_role"] is False


def test_history_is_newest_first_and_reports_the_total(api_client: TestClient) -> None:
    ask(api_client, ScriptedProvider())
    ask(api_client, ScriptedProvider(), "How many customers do we have?")

    body = api_client.get("/api/v1/sql/history", params={"limit": 5}).json()
    assert body["total"] == 2
    assert [item["question"] for item in body["items"]] == [
        "How many customers do we have?",
        QUESTION,
    ]
    assert all(item["status"] == "succeeded" for item in body["items"])


@pytest.mark.parametrize("limit", [0, 51])
def test_history_limit_is_bounded(api_client: TestClient, limit: int) -> None:
    response = api_client.get("/api/v1/sql/history", params={"limit": limit})
    assert response.status_code == 422


def test_ask_accepts_a_valid_limit_parameter(api_client: TestClient) -> None:
    provider = ScriptedProvider(
        {"generate_sql": [{"sql": "SELECT id, total_amount FROM orders ORDER BY id DESC LIMIT 3"}]}
    )
    body = ask(api_client, provider).json()
    assert body["result"]["row_count"] == 3
    assert body["validation"]["status"] == "valid"


def test_default_sql_is_the_documented_aggregate() -> None:
    """Guards against the shared fake drifting away from the assertions above."""
    assert DEFAULT_SQL.startswith("SELECT status")
