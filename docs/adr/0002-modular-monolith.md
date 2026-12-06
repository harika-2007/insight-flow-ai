# ADR-0002 — Modular monolith backend, separately deployed SPA

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

The stack is React + TypeScript + Vite for the client, Python + FastAPI for the
server. The platform has one domain, one primary database, and a single team. The
AI workload (LangGraph, embeddings) is CPU/IO-bound and shares the same data
access rules as the rest of the API.

## Decision

Deploy two units — a static SPA and a FastAPI service — and keep the backend a
**modular monolith** with explicit layers (`api` → `services` → `db`/`ai`/`rag`/
`sql_guard`). The frontend talks to the API only over JSON; it never receives a
database driver, provider SDK or secret.

Rationale: separate client and server keep the security boundary obvious (no key
in the browser), while a single API process avoids distributed transactions and
service-discovery overhead that would add risk without benefit at this scale.

## Consequences

- The SPA can be hosted independently and cached at the edge.
- One deployable API keeps local development and Compose simple.
- Layer discipline is enforced by review, not by tooling; the layering table in
  `docs/architecture.md` is the reference.
- If a module later needs independent scaling, its service layer can be extracted
  behind the same Pydantic contracts.
