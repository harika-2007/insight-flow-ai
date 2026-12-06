# Delivery roadmap

Each milestone is independently shippable, tested, and leaves the application in a
working state. Nothing in a later milestone is faked in advance.

## Milestone 0 — Foundation ✅

- Typed settings (`app/core/config.py`), fail-fast validation, `SecretStr` secrets.
- JSON logging with request correlation; access logs with duration.
- Uniform error envelope; safety error types (`unsafe_sql`, `approval_required`).
- Async PostgreSQL engine + session dependency; Alembic harness.
- `/api/health/live`, `/api/health/ready` reporting real dependency state.
- React + Vite + Tailwind shell, warm design tokens, typed API client.
- Docker Compose for Postgres, Qdrant, API and web.
- Backend test suite; README and ADRs.

**Exit criteria:** `uv run pytest` passes, `npm run build` passes, the SPA shows
live status from the API, and no capability is claimed that does not exist.

## Milestone 1 — NovaMart business data ✅

- SQLAlchemy 2.0 typed models: customers, products, orders, order_items,
  support_tickets, with relationships, cascade rules, check constraints and
  indexes matched to the read queries.
- First Alembic revision; upgrade, downgrade and `alembic check` covered by tests.
- Deterministic, idempotent seed command (`python -m scripts.seed`, `--reset`):
  50 customers, 20 products, 200 orders, 379 order items, 50 support tickets.
- Repository queries + service layer + versioned read endpoints:
  `/api/v1/analytics/{overview,revenue,top-products,customer-segments}` and
  `/api/v1/{customers,products,orders,support-tickets}` with pagination,
  filtering, sorting and validated failures.
- Analytics definitions: revenue from paid/shipped/delivered orders, monthly
  trend, top products, category mix, segment distribution, ticket distribution.
- Dashboard wired to live API data with KPI cards, three charts, recent orders
  and a support summary, each with loading, empty, error and success states.
- Tests against a real PostgreSQL database: migrations, seed reproducibility,
  ORM relationships, pagination, filtering, analytics and error handling.

**Exit criteria:** `uv run pytest` passes with `TEST_DATABASE_URL` set, `ruff` and
`mypy` are clean, `npm run build` passes, and every dashboard figure matches a
direct query against the seeded database.

## Milestone 2 — SQL Intelligence agent ✅

- `LLMProvider` protocol with a Gemini implementation over the REST API, timeouts,
  one retry on transient statuses, typed usage metadata and `LLMProviderError`
  mapping. Credentials come from settings only; no key reaches the browser.
- Approved schema catalogue that is the single source of truth for both the prompt
  and the allowlist, with a drift test against the ORM models.
- LangGraph workflow: classify intent → retrieve schema → generate SQL → validate
  → execute → summarise, with one repair attempt after a rejection and a
  measured per-node trace.
- SQLGlot read-only guard: single `SELECT` only, approved tables and `public`
  schema only, no system catalogues, no `SELECT INTO`, no row locking, no
  filesystem/sleep/sequence functions, injected row limit.
- Guarded executor: `READ ONLY` transaction, `statement_timeout`, row cap,
  dedicated `SQL_DATABASE_URL` role with `SELECT`-only grants, JSON-safe values.
- `sql_query_history` table (second Alembic revision) recording every run,
  including refusals and failures.
- Endpoints: `POST /api/v1/sql/ask`, `GET /api/v1/sql/history`,
  `GET /api/v1/sql/schema`, returning the question, SQL, validation verdict,
  rows, columns, duration, explanation, chart hint and trace.
- SQL Intelligence page: question input, example questions, live status, SQL
  viewer with validation indicator, results table, chart, execution time,
  explanation, processing trace, history and guardrails panels.
- Tests: guard (valid/invalid/destructive/stacked/unauthorized/timeout-adjacent),
  workflow routing and repair with a scripted provider, and end-to-end API tests
  against the real seeded database, including execution errors and a real
  statement timeout.

**Exit criteria:** `uv run pytest` passes with `TEST_DATABASE_URL` set, `ruff` and
`mypy` are clean, `npm run build` passes, and generated SQL is verified against the
running NovaMart database. A live provider call is only claimed when a credential
is configured.

## Milestone 3 — Knowledge Intelligence (RAG) ✅

- PDF, DOCX and TXT upload with layered validation: extension allow-list,
  streaming size cap, magic-byte checks, zip-expansion cap, NUL-byte rejection
  and basename-only filenames.
- Text extraction per page (PDF), per paragraph/table (DOCX) and per file (TXT),
  normalised with Unicode NFKC, CRLF collapse, control-character removal and
  whitespace squeezing.
- Configurable overlapping chunking that never crosses a page boundary, so a page
  citation is always exact.
- `EmbeddingProvider` protocol with a Gemini backend (document/query task types,
  100-chunk batches, key in a header) and a deterministic lexical fallback used
  when no credential exists. The active backend is reported everywhere.
- Qdrant over REST: collection bootstrap with the configured dimensions, upsert,
  similarity search with a threshold and optional document filter, point counting
  and deletion. An in-process cosine store stands in when `QDRANT_URL` is unset
  and is reported as non-persistent.
- `knowledge_documents` and `knowledge_query_history` (fourth Alembic revision)
  holding metadata, processing status, error reasons and answer provenance.
- Grounded answers: citations are rebuilt from retrieved chunks, out-of-range
  citation numbers are discarded, ungrounded answers carry no citations, and the
  model is not called when retrieval returns nothing.
- Endpoints: `POST /knowledge/upload`, `GET /knowledge/documents`,
  `DELETE /knowledge/documents/{id}`, `POST /knowledge/ask`,
  `GET /knowledge/history`, `GET /knowledge/config`.
- Knowledge Intelligence page: upload with client checks and status, document
  list with indexing state and deletion, question panel, answer card with
  citations and page numbers, processing trace, history, pipeline configuration.
- Tests: extraction and rejection for every format, chunk size/overlap/page
  boundaries, embedding wire format, Qdrant request shapes via mock transport,
  citation resolution, and end-to-end API tests against PostgreSQL plus real
  Qdrant integration tests.

**Exit criteria:** `uv run pytest` passes with `TEST_DATABASE_URL` (and
`TEST_QDRANT_URL` for the Qdrant tests), `ruff` and `mypy` are clean,
`npm run build` passes, and a real upload → embed → retrieve → answer round trip
cites the correct document and page. Verified against live Gemini embeddings and
generation with a configured key.

## Milestone 4 — Conversations and orchestration (next)

- Conversation and message persistence; multi-turn context for both agents.
- Agent routing between document retrieval and SQL, with a combined answer.
- Streaming responses and intermediate step events.
- Cancellation and per-conversation limits; provider metadata stored per message.
- Retrieval evaluation set for recall and citation precision.

## Milestone 5 — Approvals and audit

- Pending-action model with payload hash and reviewer decision.
- Approval UI, execution only after approval, append-only audit events.
- Notification of blocked actions.

## Milestone 6 — Hardening

- OpenAPI → TypeScript generation in CI, coverage thresholds, `ruff` + `mypy` gates.
- Rate limiting and per-user scoping for `/sql/ask`; cost accounting per run.
- Structured metrics, container images pinned by digest.
- End-to-end test for the primary analyst journey.
