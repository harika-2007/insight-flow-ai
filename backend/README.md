# InsightFlow AI — Backend

FastAPI service providing the platform API, the LLM provider layer, the LangGraph
SQL workflow with guarded read-only execution, and the document knowledge base
(extraction, chunking, embeddings, Qdrant retrieval, grounded answers). The
approval workflow and conversation memory are later milestones.

## Layout

```
app/
├── main.py            application factory + lifespan
├── api/               HTTP layer (routers, dependencies)
│   ├── routes/        health probes
│   └── v1/            versioned business API
├── core/              config, logging, errors, middleware, constants
├── db/                async engine, sessions, declarative base, seed dataset
├── models/            SQLAlchemy 2.0 typed ORM models + domain enums
├── repositories/      SQL construction (pagination, aggregates)
├── schemas/           Pydantic contracts, query filters, response models
├── services/          business rules: revenue, pagination, SQL agent orchestration
├── ai/                provider protocol, Gemini client, prompts, LangGraph agent
├── sql_guard/         approved catalogue, SQLGlot validator, read-only executor
├── knowledge/         upload validation, extraction, chunking, embeddings,
│                     Qdrant client, retrieval, grounding prompts
scripts/seed.py        explicit dataset command
migrations/            Alembic environment and revisions
```

## Run locally

```bash
cd backend
uv sync
cp ../.env.example ../.env      # then set DATABASE_URL

uv run alembic upgrade head
uv run python -m scripts.seed
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- API docs: http://127.0.0.1:8000/docs
- Liveness: http://127.0.0.1:8000/api/health/live
- Readiness: http://127.0.0.1:8000/api/health/ready
- Overview: http://127.0.0.1:8000/api/v1/analytics/overview

## Seed command

```bash
uv run python -m scripts.seed           # upsert (idempotent)
uv run python -m scripts.seed --reset   # truncate first, then load
```

The generator uses a fixed random seed, so the dataset is identical on every
machine. It is never invoked at application startup.

## SQL agent

`POST /api/v1/sql/ask` turns a question into one validated `SELECT`:

```
classify_intent -> retrieve_schema -> generate_sql -> validate_sql -> execute_sql -> summarize_results
                     ^                |                   |
                     |                +-- repair (once) <-+
                     +-- END when the question is not about business data
```

- `app/ai/provider.py` — vendor-free `LLMProvider` protocol; `app/ai/gemini.py`
  calls the Generative Language REST API with a timeout and one retry on
  transient statuses. No credential means `503 llm_not_configured`.
- `app/ai/agent/` — the LangGraph state, nodes and compiled graph. Every node
  records real timings in the response trace.
- `app/sql_guard/catalog.py` — the approved tables, columns, join paths and
  business rules. It feeds both the prompt and the validator's allowlist.
- `app/sql_guard/validator.py` — SQLGlot AST policy: one statement, `SELECT` only,
  approved tables, no system catalogues, no `SELECT INTO`/row locking/dangerous
  functions, injected row limit.
- `app/sql_guard/executor.py` — `READ ONLY` transaction, `statement_timeout`, row
  cap, JSON-safe values, timeout and execution errors mapped to `AppError`.
- `app/services/sql_agent.py` — runs the graph, builds the response and records the
  run in `sql_query_history` (second Alembic revision).

Create the read-only role and point `SQL_DATABASE_URL` at it:

```sql
CREATE ROLE insightflow_readonly LOGIN PASSWORD '<local-only>';
GRANT CONNECT ON DATABASE insightflow TO insightflow_readonly;
GRANT USAGE ON SCHEMA public TO insightflow_readonly;
GRANT SELECT ON customers, products, orders, order_items, support_tickets
  TO insightflow_readonly;
```

## Knowledge base

`/api/v1/knowledge/*` turns uploaded documents into cited answers:

```
upload -> validate -> extract -> clean -> chunk -> embed -> Qdrant
question -> embed -> search -> generate from excerpts -> rebuild citations
```

- `app/knowledge/extraction.py` — extension allow-list, streaming size limit,
  magic-byte checks (`%PDF-`, DOCX zip with `word/document.xml`), zip-expansion
  cap, NUL-byte rejection, basename-only filenames, text normalisation.
- `app/knowledge/chunking.py` — overlapping windows cut near sentence boundaries
  that never cross a page boundary, so page citations stay exact.
- `app/knowledge/embeddings.py` — `EmbeddingProvider` protocol with
  `GeminiEmbeddingProvider` (document/query task types, 100-chunk batches, key in
  a header) and `LocalHashEmbeddingProvider`, a deterministic lexical fallback.
- `app/knowledge/vector_store.py` — `QdrantVectorStore` over the REST API
  (collection bootstrap, upsert, query, count, delete) and an in-process cosine
  store used when `QDRANT_URL` is unset.
- `app/knowledge/retrieval.py` — query embedding, thresholded search and payload
  validation; malformed hits never become citations.
- `app/services/knowledge.py` — ingestion status handling, duplicate rejection and
  the grounding rules: citation numbers are range-checked and every citation is
  rebuilt from the stored chunk. Retrieval that finds nothing skips generation.

Run Qdrant locally with Compose (`docker compose up -d qdrant`) and set
`QDRANT_URL=http://127.0.0.1:6333`. Without a Gemini credential the lexical
embedder is used; `/api/v1/knowledge/config` reports which backend is active.

## Quality gates

```bash
uv run pytest
uv run ruff check .
uv run mypy

# Integration suite against a real PostgreSQL database and Qdrant
TEST_DATABASE_URL=postgresql+asyncpg://insightflow:<password>@127.0.0.1:5432/insightflow_test \
TEST_QDRANT_URL=http://127.0.0.1:6333 \
  uv run pytest
```

`TEST_DATABASE_URL` must point at a database that can be emptied: the suite
truncates the business tables between tests and runs real Alembic migrations
(including `downgrade base`). Without the variable, those tests are skipped and
the unit suite still runs.

## Migrations

```bash
uv run alembic revision --autogenerate -m "describe change"
uv run alembic upgrade head
uv run alembic downgrade -1
uv run alembic check            # fails when a model change has no migration
```

`migrations/env.py` imports `app.models` so autogenerate sees every table, and
reads `DATABASE_URL` from the typed settings — credentials are never duplicated in
`alembic.ini`.

## Current status

Implemented: typed configuration, structured logging, uniform error envelope,
async database layer, health probes, NovaMart schema and migrations, deterministic
seed data, paginated read endpoints, analytics aggregates, the LLM provider layer,
the LangGraph SQL workflow, the SQLGlot read-only guard, guarded execution on a
`SELECT`-only role, query history, document upload and indexing (PDF/DOCX/TXT),
configurable chunking, embeddings, Qdrant retrieval, grounded answers with
citations, plus tests for all of it.

Not implemented: conversation memory, cross-agent routing, the approval workflow,
authentication and rate limiting. The API reports AI features as disabled unless a
real provider credential is configured — nothing is simulated.
