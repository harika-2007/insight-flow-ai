"""Domain error types and the uniform API error envelope.

Clients always receive::

    {"error": {"code": "...", "message": "...", "request_id": "...", "details": ...}}

The error types below also encode the platform's safety rules: unsafe SQL is
rejected, and business actions that leave the system require human approval.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import current_request_id

logger = logging.getLogger(__name__)

HTTP_ERROR_CODES: dict[int, str] = {
    status.HTTP_401_UNAUTHORIZED: "unauthenticated",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limited",
}


class AppError(Exception):
    """Base class for expected, domain-level failures."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "internal_error"
    message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None, *, details: Any | None = None) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message
        self.details = details


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"
    message = "The requested resource does not exist."


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "conflict"
    message = "The request conflicts with the current state of the resource."


class DatabaseUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "database_unavailable"
    message = "The database is not available."


class LLMProviderError(AppError):
    status_code = status.HTTP_502_BAD_GATEWAY
    code = "llm_provider_error"
    message = "The language model provider did not return a usable response."


class LLMNotConfiguredError(AppError):
    """Raised when an AI feature is requested without a provider credential."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "llm_not_configured"
    message = (
        "No LLM provider credential is configured, so AI features are disabled. "
        "Set GEMINI_API_KEY on the backend to enable them."
    )


class UnsafeSQLError(AppError):
    """Raised when generated SQL fails the read-only guard."""

    status_code = status.HTTP_400_BAD_REQUEST
    code = "unsafe_sql"
    message = "The generated SQL statement was rejected; only read-only statements are allowed."


class SQLExecutionError(AppError):
    """Raised when a guarded statement is rejected by PostgreSQL at runtime."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "sql_execution_failed"
    message = "The generated query could not be executed against the database."


class SQLTimeoutError(AppError):
    """Raised when a query runs longer than SQL_STATEMENT_TIMEOUT_MS."""

    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    code = "sql_timeout"
    message = "The query exceeded the statement timeout and was cancelled."


class ApprovalRequiredError(AppError):
    """Raised when an action needs an explicit human decision before execution."""

    status_code = status.HTTP_409_CONFLICT
    code = "approval_required"
    message = "This action requires explicit human approval before it can be executed."


def error_payload(
    code: str, message: str, details: Any | None = None, request_id: str | None = None
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id or current_request_id(),
            "details": details,
        }
    }


def register_exception_handlers(app: FastAPI, *, debug: bool = False) -> None:
    """Attach handlers so every failure uses the same envelope."""

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        logger.warning(
            "handled application error",
            extra={"error_code": exc.code, "status_code": exc.status_code},
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {
                "location": list(error.get("loc", ())),
                "message": error.get("msg", ""),
                "type": error.get("type", ""),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=error_payload(
                "validation_error", "The request payload failed validation.", details
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = HTTP_ERROR_CODES.get(exc.status_code, "http_error")
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(code, str(exc.detail)),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled exception",
            extra={"path": request.url.path, "method": request.method},
        )
        message = (
            f"{type(exc).__name__}: {exc}"
            if debug
            else "An unexpected error occurred while processing the request."
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_payload("internal_error", message),
        )
