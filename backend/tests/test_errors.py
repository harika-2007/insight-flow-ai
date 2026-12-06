"""Every error path must return the documented envelope."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Environment, Settings
from app.core.errors import ApprovalRequiredError, UnsafeSQLError
from app.main import create_app


class QueryPayload(BaseModel):
    rows: int


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"]
    assert error["request_id"]


def test_request_id_header_is_echoed(client: TestClient) -> None:
    response = client.get("/api/health/live", headers={"X-Request-ID": "test-correlation-id"})

    assert response.headers["X-Request-ID"] == "test-correlation-id"


def test_request_id_is_generated_when_absent(client: TestClient) -> None:
    first = client.get("/api/health/live")
    second = client.get("/api/health/live")

    assert len(first.headers["X-Request-ID"]) == 32
    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


def test_validation_error_uses_error_envelope() -> None:
    settings = Settings(_env_file=None, environment=Environment.test, log_level="WARNING")
    app = create_app(settings)

    @app.post("/_test/validate", include_in_schema=False)
    async def validate(payload: QueryPayload) -> dict[str, int]:
        return {"rows": payload.rows}

    with TestClient(app) as test_client:
        response = test_client.post("/_test/validate", json={"rows": "not-a-number"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["location"] == ["body", "rows"]


def test_domain_errors_carry_safety_codes(client: TestClient) -> None:
    app = client.app

    @app.get("/_test/unsafe-sql", include_in_schema=False)
    async def unsafe_sql() -> None:
        raise UnsafeSQLError("DELETE is not allowed.")

    @app.get("/_test/approval", include_in_schema=False)
    async def approval() -> None:
        raise ApprovalRequiredError()

    unsafe = client.get("/_test/unsafe-sql")
    assert unsafe.status_code == 400
    assert unsafe.json()["error"]["code"] == "unsafe_sql"
    assert unsafe.json()["error"]["message"] == "DELETE is not allowed."

    approval_response = client.get("/_test/approval")
    assert approval_response.status_code == 409
    assert approval_response.json()["error"]["code"] == "approval_required"
