"""Health endpoints must report real state, never optimistic constants."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_liveness_returns_service_identity(client: TestClient) -> None:
    response = client.get("/api/health/live")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "status": "ok",
        "service": "InsightFlow AI",
        "version": "0.1.0",
        "environment": "test",
    }


def test_readiness_is_degraded_without_database(client: TestClient) -> None:
    response = client.get("/api/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"] == {"database": "not_configured"}
    assert body["llm_configured"] is False


def test_service_root_advertises_docs(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["docs"] == "/docs"


def test_openapi_schema_is_generated(client: TestClient) -> None:
    response = client.get("/api/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert "/api/health/live" in schema["paths"]
    assert "/api/health/ready" in schema["paths"]
