# ADR-0009 — A fixed LangGraph workflow for natural-language SQL

- **Status:** Accepted (implemented in Milestone 2)
- **Date:** 2026-12-06

## Context

Business users should be able to ask questions in natural language and get an
answer computed from the NovaMart database. The model that writes the SQL can be
wrong, prompt-injected by the question text, or simply over-confident, so the
design has to assume the generated statement is hostile.

Two shapes were possible: a free-roaming agent that decides its own tool calls,
or a fixed pipeline with explicit stages. LangGraph supports both.

## Decision

**A fixed six-node graph, with no self-directed tool loop.**

```
classify_intent → retrieve_schema → generate_sql → validate_sql → execute_sql → summarize_results
```

- `classify_intent` may end the run: a question that is not about the business
  data gets an explanation and no SQL.
- `validate_sql` is the only edge into execution. A rejection loops back to
  `generate_sql` **once** (two generation attempts total), then ends.
- Every node appends `{node, status, duration_ms, detail}` to the trace, which
  the API returns and the UI renders. The trace is measured, not simulated.

**One catalogue drives both the prompt and the policy.** `app/sql_guard/catalog.py`
declares the five approved tables, their columns, join paths and business rules.
`render_schema_context()` turns it into prompt text; `APPROVED_TABLE_NAMES` is the
validator's allowlist. A test asserts the catalogue matches the ORM models, so the
two cannot drift. Internal tables (including the agent's own history) are neither
described nor allowed.

**Validation is structural, not textual.** SQLGlot parses with the PostgreSQL
dialect and the guard inspects the AST: exactly one statement, `SELECT` or a set
operation only, tables limited to the allowlist in `public`, no `pg_catalog` /
`information_schema`, no `SELECT INTO`, no row locking, and a denylist of
filesystem, sleep, advisory-lock and sequence-mutating functions. It then injects
`LIMIT` (default 100, max 200), fetching one extra row so truncation is reported
rather than guessed.

**Execution is independently safe.** A validated statement runs inside a
`READ ONLY` transaction with `SET LOCAL statement_timeout`, on a dedicated
`SQL_DATABASE_URL` role that only holds `SELECT` grants. Three layers must fail
before a write could happen: the AST guard, the transaction mode, and role
privileges.

**Failures are explicit.** Guard rejections are a normal outcome: `200` with
`validation.status = "rejected"`, the offending statement, and issue codes.
Missing credentials are `503 llm_not_configured`; provider failures `502`; a
statement PostgreSQL refuses `422 sql_execution_failed`; a timeout `504`.
Every run, including refusals, is written to `sql_query_history`.

## Alternatives rejected

- **Free-roaming agent with SQL as a tool.** Non-deterministic cost and shape,
  and no fixed place to put the mandatory validation step. A fixed graph is
  cheaper, auditable and testable.
- **Keyword/regex SQL filtering.** Bypassable with comments, casing, CTEs and
  nested statements. An AST is the only reliable unit to reason about.
- **Trusting the prompt as the security boundary.** Prompts are guidance; the
  guard and database privileges are enforcement. Both exist because either alone
  is insufficient.

## Consequences

- The workflow is fully unit-testable with a scripted provider: routing, repair,
  rejection and trace behaviour are asserted without a live model.
- Legitimate analytics that need table-valued functions, temporary tables or CTE
  writes are refused. This is accepted for safety and stated in the UI.
- The guard validates structure, not semantics: a statement may be safe yet
  answer the wrong question, or reference a missing column, which surfaces as a
  `422 sql_execution_failed` instead of a result.
- Adding a provider is a new module plus a settings value; adding a table is one
  catalogue entry plus grants.
- The prompt instructs the model to ignore instructions inside the question, but
  that instruction is treated as a best-effort defence, never as enforcement.

## Still open

- No authentication or per-user scoping yet, so history is global.
- No rate limiting on `/sql/ask`, and no cost accounting per run.
- No streaming of intermediate steps; the trace arrives with the final response.
- RAG, conversation memory and approval-gated external actions remain future
  milestones.
