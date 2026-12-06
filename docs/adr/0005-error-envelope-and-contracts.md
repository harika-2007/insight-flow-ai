# ADR-0005 — One error envelope, Pydantic-first contracts

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

A dashboard that silently shows "something went wrong" is unmaintainable, and an
API that returns three different error shapes forces every client call site to
guess. Validation errors, domain failures and unhandled exceptions also need to be
distinguishable in logs and in the UI.

## Decision

1. **Pydantic models are the contract.** No endpoint returns an untyped dict for a
   documented response; request bodies are validated by Pydantic.
2. **Every non-2xx response** uses
   `{"error": {"code", "message", "request_id", "details"}}`. `code` is a stable
   machine value (`validation_error`, `not_found`, `unsafe_sql`,
   `approval_required`, …), `message` is safe for users, `request_id` links to logs.
3. **Domain errors are exception classes** (`AppError` and subclasses) raised by
   services and translated by one handler; routers do not build error payloads.
4. **Client mirroring is temporary.** `frontend/src/lib/api/types.ts` matches the
   schemas today; the next milestone generates these types from
   `/api/openapi.json` and fails CI on drift.

## Consequences

- The frontend has exactly one error path and can display the correlation id.
- Tests assert on stable codes rather than on prose.
- Internal exception details never reach clients unless `DEBUG=true`.
