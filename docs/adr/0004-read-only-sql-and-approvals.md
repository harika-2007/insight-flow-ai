# ADR-0004 — Read-only SQL execution and human approval gates

- **Status:** Accepted (enforcement implemented in Milestones 5–6)
- **Date:** 2026-12-06

## Context

The platform lets a model translate business questions into SQL and propose
external actions. A model can be wrong, manipulated by retrieved content, or
simply over-confident. Executing generated SQL with write permissions, or letting
an agent send an email or close a ticket directly, converts a bad answer into a
data-loss or reputational incident.

## Decision

**SQL.** Generated statements run inside a dedicated read-only path:

1. A PostgreSQL role with `SELECT`-only grants on the analytics schema; no DDL/DML
   privileges exist for that connection.
2. A guard that accepts exactly one statement, rejects DDL/DML/`RETURNING`-based
   writes and statement-stacking attempts, and requires a `SELECT`/`WITH` prefix.
3. Server-side limits: `SQL_MAX_ROWS` row cap and `SQL_STATEMENT_TIMEOUT_MS` timeout,
   both from settings.
4. Rejections raise `UnsafeSQLError` → `400 unsafe_sql`; nothing is retried blindly.

**External actions.** Emailing, messaging, ticket updates and record mutations are
never executed inline. They are stored as pending approvals containing the actor,
payload and a hash of what will be executed. Execution requires an explicit human
decision and appends an audit event. Missing approval raises
`ApprovalRequiredError` → `409 approval_required`.

## Consequences

- A compromised or hallucinating model cannot destroy data or contact customers on
  its own.
- Some legitimate analytics (temporary tables, CTE writes) are unsupported; this is
  accepted for safety.
- Both error types already exist in `app/core/errors.py`, so future endpoints cannot
  silently bypass the rules.
- Approval latency is a product concern; the UI must make pending actions obvious.
