# InsightFlow AI

**Autonomous enterprise intelligence platform** — ask questions about business data
in natural language, get retrieval-grounded analysis, and run guarded read-only SQL
against a warehouse.

Built as a production-oriented engineering project: clean layering, typed contracts,
observable services and explicit safety boundaries.

> **Status: Milestone 3 (Knowledge Intelligence / RAG).** The platform shell,
> NovaMart schema and seed, versioned analytics API, live dashboard, the
> natural-language SQL agent and the document knowledge base are implemented and
> tested. The SQL agent runs a LangGraph workflow behind a SQLGlot read-only guard
> on a `SELECT`-only PostgreSQL role. The knowledge base accepts PDF, DOCX and TXT,
> extracts and chunks text, embeds it into Qdrant, and answers only from retrieved
> excerpts whose citations are rebuilt from the stored chunks. Conversation
> memory, cross-agent routing and the approval workflow are **not implemented
> yet** — they are listed in [`docs/roadmap.md`](docs/roadmap.md). No AI answer is
> ever simulated: without a provider credential the endpoints answer
> `503 llm_not_configured`.

## Visual preview

Every image below is captured from the running application against the seeded
NovaMart dataset. No mock-ups, no stock imagery, no invented numbers.

### Overview dashboard

![InsightFlow AI overview dashboard: total revenue $139,575.50, 164 paid orders, $851.07 average order value, 50 customers, a monthly revenue line chart, a customer segment donut, top products and revenue by category bar charts, support ticket distribution and the six most recent orders](docs/screenshots/dashboard.png)

Revenue is read from `orders.total_amount` for `paid`, `shipped` and `delivered`
orders only: $139,575.50 across 164 paid orders, $851.07 on average, from 200
orders placed by 50 customers.

### SQL Intelligence

![SQL Intelligence page: the question "Which cities generate the most revenue?", the agent's business answer naming Chicago at 26,663.00 USD, execution 55 ms, 12 rows, validation valid, the generated SELECT over customers and orders, the 12-row result table, a revenue-by-city bar chart and the six-step processing trace](docs/screenshots/sql-intelligence.png)

The agent wrote a single `SELECT` over `customers` and `orders`, SQLGlot marked
it valid, it ran on the read-only connection in 55 ms and returned 12 rows.

### Knowledge Intelligence

![Knowledge Intelligence page: three indexed documents (nova-support.docx, nova-shipping.txt, nova-handbook.pdf), the answer "The warranty period for hardware is 24 months from the date of delivery", and a citation to nova-handbook.pdf page 2 with 0.83 similarity](docs/screenshots/knowledge-intelligence.png)

The answer is written only from retrieved excerpts. The citation — document,
page and verbatim quote — is rebuilt from the stored chunk, never from the
model's reply.

### System architecture

```mermaid
flowchart LR
  subgraph Browser
    UI["React + TypeScript SPA<br/>Vite · Tailwind · Recharts"]
  end

  subgraph Backend["FastAPI backend"]
    API["/api/v1 routes<br/>one error envelope"]
    ANALYTICS["Analytics service<br/>revenue definition · pagination"]
    AGENT["LangGraph SQL agent<br/>6 fixed nodes"]
    GUARD["SQLGlot read-only guard<br/>single SELECT · approved tables"]
    KNOW["Knowledge service<br/>validate → extract → chunk → index"]
    RETRIEVE["Retrieval + grounding<br/>citation rebuilt from chunk"]
  end

  subgraph Provider["Model provider"]
    GEMINI["Gemini API<br/>chat model · gemini-embedding-001"]
  end

  subgraph Storage["Storage"]
    POSTGRES[("PostgreSQL 16<br/>NovaMart data · documents<br/>SQL + question history")]
    QDRANT[("Qdrant<br/>chunk vectors + payload")]
  end

  UI -->|"REST · /api/v1"| API
  API --> ANALYTICS --> POSTGRES
  API --> AGENT --> GEMINI
  AGENT --> GUARD -->|"validated SELECT"| POSTGRES
  API --> KNOW --> GEMINI
  KNOW --> QDRANT
  API --> RETRIEVE --> GEMINI
  RETRIEVE --> QDRANT
```

The frontend never talks to a database, the vector store or the model provider
directly: every call goes through the versioned API, and every provider
credential stays server-side.

### AI workflows

Two explicit pipelines, no free-roaming agent loop. The SQL agent is a fixed
LangGraph state machine:

```mermaid
flowchart TD
  Q["Business question"] --> C["1 · Classify intent"]
  C -->|"not answerable from data"| REFUSE["Refuse with a reason"]
  C --> S["2 · Retrieve schema<br/>approved tables only"]
  S --> G["3 · Generate SQL<br/>one SELECT"]
  G --> V{"4 · Validate with SQLGlot"}
  V -->|"rejected"| REPAIR["One repair attempt"]
  REPAIR --> V
  V -->|"still invalid"| BLOCK["Blocked · statement never executed"]
  V -->|"valid"| E["5 · Execute read-only<br/>SELECT-only role · 5 s timeout"]
  E --> SUM["6 · Summarise rows"]
  SUM --> HISTORY[("Query history")]
```

Ingestion and retrieval are separate paths that meet at the vector store:

```mermaid
flowchart TD
  FILE["PDF · DOCX · TXT upload"] --> VALIDATE["Validate<br/>extension · magic bytes · 10 MiB while reading"]
  VALIDATE --> EXTRACT["Extract text per page"]
  EXTRACT --> CLEAN["Clean and normalise"]
  CLEAN --> CHUNK["Chunk 900/150<br/>never across a page boundary"]
  CHUNK --> EMBED["Embed chunks"]
  EMBED --> STORE[("Qdrant collection<br/>vector + document, page, text")]

  ASK["Question"] --> QEMBED["Embed question"]
  QEMBED --> SEARCH["Search top 5<br/>min similarity 0.30"]
  STORE -.-> SEARCH
  SEARCH -->|"nothing above threshold"| INSUFFICIENT["insufficient_sources<br/>model is not called"]
  SEARCH -->|"excerpts"| GENERATE["Generate from excerpts only"]
  GENERATE --> CITE["Map citation numbers back to chunks"]
  CITE --> ANSWER["Answer + document, page, quote"]
```

## Milestones

| # | Milestone | State |
| --- | --- | --- |
| 1 | Foundation and data platform: typed settings, error envelope, async data layer, NovaMart schema, seed, analytics and read APIs, dashboard | ✅ implemented |
| 2 | SQL Intelligence: LangGraph workflow, SQLGlot guard, read-only execution, query history, SQL console | ✅ implemented |
| 3 | Knowledge Intelligence: PDF/DOCX/TXT ingestion, chunking, embeddings, Qdrant retrieval, grounded answers with page-level citations | ✅ implemented |
| 4 | Conversation memory, cross-agent routing, human-approved actions | ⏳ planned — see [`docs/roadmap.md`](docs/roadmap.md) |

## Stack

| Area | Choice |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, Recharts |
| Backend | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async) |
| Database | PostgreSQL 16, Alembic migrations |
| AI orchestration | LangGraph (fixed six-node SQL workflow) + retrieval pipeline |
| LLM | Gemini behind a provider protocol |
| SQL policy | SQLGlot AST guard + read-only PostgreSQL role |
| RAG | PDF/DOCX/TXT parsing, page-aware chunking, Gemini or lexical embeddings, Qdrant over REST |
| Infrastructure | Docker Compose |

## Repository layout

```
backend/            FastAPI application, tests, Alembic migrations, seed command
  app/models/       SQLAlchemy 2.0 typed ORM models
  app/repositories/ SQL query construction
  app/services/     business rules (revenue definition, pagination, analytics)
  app/schemas/      Pydantic contracts
  app/ai/           provider protocol, Gemini client, prompts, LangGraph agent
  app/sql_guard/    approved catalogue, SQLGlot validator, read-only executor
  app/knowledge/    validation, extraction, chunking, embeddings, Qdrant, prompts
  app/api/v1/       versioned HTTP surface (reads + SQL agent + knowledge base)
  scripts/seed.py   explicit, idempotent dataset command
frontend/           React + Vite SPA (dashboard, SQL Intelligence, Knowledge Intelligence)
docs/architecture.md  system design, data model, contracts, status
docs/api.md         endpoint reference
docs/adr/           architecture decision records
docs/roadmap.md     milestone plan
docker-compose.yml  postgres, qdrant, api, web
.env.example        every environment variable, no real secrets
```

## Quickstart with Docker Compose

```bash
cp .env.example .env               # set POSTGRES_PASSWORD and DATABASE_URL
docker compose up -d postgres qdrant  # database and vector store for the first run

cd backend
uv sync
uv run alembic upgrade head   # create the schema
uv run python -m scripts.seed # load the NovaMart dataset (idempotent)
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev                   # http://127.0.0.1:5173
```

The dev server proxies `/api` to `127.0.0.1:8000`, so the browser stays same-origin.

- Dashboard: <http://127.0.0.1:5173>
- API docs: <http://127.0.0.1:8000/docs>
- Readiness: <http://127.0.0.1:8000/api/health/ready>

Set `DATABASE_URL=postgresql+asyncpg://insightflow:<password>@127.0.0.1:5432/insightflow`
for the local API, or `@postgres:5432` inside Compose.

## Environment variables

Every variable is declared in [`.env.example`](.env.example); nothing below has a
real value committed. Required values are marked, the rest have working defaults.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | — (**required**) | Async SQLAlchemy URL for the application database |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `insightflow` / `change-me-local-only` / `insightflow` | Compose only: initialise the Postgres container |
| `GEMINI_API_KEY` | empty | Provider credential; empty keeps AI features off and reported as such |
| `LLM_PROVIDER` / `LLM_MODEL` / `LLM_TIMEOUT_SECONDS` | `gemini` / `gemini-3.5-flash-lite` / `60` | Provider selection and request timeout |
| `SQL_DATABASE_URL` | empty | `SELECT`-only connection used for generated SQL; empty falls back to `DATABASE_URL` in a read-only transaction |
| `SQL_DEFAULT_ROW_LIMIT` / `SQL_MAX_ROWS` / `SQL_STATEMENT_TIMEOUT_MS` | `100` / `200` / `5000` | Result limits and statement timeout |
| `SQL_HISTORY_LIMIT` | `25` | Default page size for the SQL history endpoint |
| `QDRANT_URL` | `http://localhost:6333` | Vector store; empty selects the in-process, non-persistent store |
| `QDRANT_API_KEY` / `QDRANT_COLLECTION` | empty / `insightflow_documents` | Vector store auth and collection name |
| `EMBEDDING_PROVIDER` | `gemini` | `gemini` (needs a key) or `local-hash` (deterministic lexical fallback) |
| `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS` / `EMBEDDING_TIMEOUT_SECONDS` | `gemini-embedding-001` / `768` / `30` | Embedding model; changing dimensions needs a new collection |
| `KNOWLEDGE_CHUNK_SIZE` / `KNOWLEDGE_CHUNK_OVERLAP` | `900` / `150` | Chunking; overlap must stay below the chunk size |
| `KNOWLEDGE_MAX_UPLOAD_BYTES` | `10485760` | Upload cap, enforced while reading |
| `KNOWLEDGE_DEFAULT_TOP_K` / `KNOWLEDGE_MAX_TOP_K` / `KNOWLEDGE_SCORE_THRESHOLD` | `5` / `10` / `0.30` | Retrieval breadth and the minimum similarity for a source |
| `CORS_ORIGINS` | local Vite origins | Allowed browser origins (JSON array) |
| `ENVIRONMENT` / `DEBUG` / `LOG_LEVEL` / `APP_VERSION` / `REPORTING_CURRENCY` | `development` / `false` / `INFO` / `0.1.0` / `USD` | Runtime and presentation settings |
| `VITE_API_BASE_URL` (frontend) | empty | Empty in development (the Vite proxy handles `/api`); set to the API origin for a separate deployment |

## The NovaMart dataset

A fictional retail company used as the demonstration dataset. It is generated in
code with a fixed seed, so every machine gets identical rows and totals.

| Entity | Rows | Notes |
| --- | --- | --- |
| Customers | 50 | 12 cities, 4 segments, registrations 2024–2026 |
| Products | 20 | 6 categories, prices $24.00–$1,299.00, two out of stock |
| Orders | 200 | Jan 2025 – Jun 2026, six statuses, seasonal peaks |
| Order items | 379 | 1–4 lines per order, snapshot unit prices |
| Support tickets | 50 | 6 categories, 4 priorities, 4 statuses |

```bash
uv run python -m scripts.seed           # upsert; re-running changes nothing
uv run python -m scripts.seed --reset   # truncate, then load a clean dataset
```

Seeding is a development command only; it never runs during application startup.

## Enabling the SQL agent

The agent needs a provider credential and a read-only database role. Create the
role once, as a database owner:

```sql
CREATE ROLE insightflow_readonly LOGIN PASSWORD '<local-only>';
GRANT CONNECT ON DATABASE insightflow TO insightflow_readonly;
GRANT USAGE ON SCHEMA public TO insightflow_readonly;
GRANT SELECT ON customers, products, orders, order_items, support_tickets
  TO insightflow_readonly;
```

Then set both values in `.env` and restart the API:

```ini
# Key stays on the server; it is never sent to the browser.
GEMINI_API_KEY=<your key>
# Generated SQL runs over this connection, not the application one.
SQL_DATABASE_URL=postgresql+asyncpg://insightflow_readonly:<password>@127.0.0.1:5432/insightflow
```

`/api/health/ready` then reports `llm_configured: true` and `/api/v1/sql/schema`
reports `read_only_role: true`. Without a key the agent stays disabled and
answers `503 llm_not_configured`; the schema, guardrail and history panels in the
UI remain live. Without `SQL_DATABASE_URL` the AST guard and the `READ ONLY`
transaction still apply, but `read_only_role` is reported as `false`.

## Enabling the knowledge base

Upload and retrieval work without any credential: the embedding backend falls
back to a deterministic lexical index (`local-hash`), which the API reports so the
UI can say retrieval matches words rather than meaning. With a Gemini key the
semantic backend is used instead:

```ini
GEMINI_API_KEY=<your key>
EMBEDDING_PROVIDER=gemini
EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIMENSIONS=768
QDRANT_URL=http://127.0.0.1:6333
```

Changing `EMBEDDING_DIMENSIONS` requires a new `QDRANT_COLLECTION` (the API
reports the mismatch instead of mixing vector sizes) and re-indexing the
documents. Without `QDRANT_URL` vectors are kept in an in-process store: upload
and retrieval still work, but the API reports `backend: "memory"` and nothing
survives a restart.

`GET /api/v1/knowledge/config` always reports what is actually running, and the
Knowledge Intelligence page repeats it in the pipeline panel.

## API surface

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health/live` | Process liveness |
| GET | `/api/health/ready` | Dependency readiness (database, LLM credential) |
| GET | `/api/v1/analytics/overview` | Revenue, orders, customers, AOV, status distributions |
| GET | `/api/v1/analytics/revenue` | Monthly revenue trend (zero-filled) |
| GET | `/api/v1/analytics/top-products` | Best sellers plus revenue by category |
| GET | `/api/v1/analytics/customer-segments` | Segment distribution and revenue |
| GET | `/api/v1/customers` | Paginated, searchable customer directory |
| GET | `/api/v1/products` | Paginated catalogue with price/stock filters |
| GET | `/api/v1/orders` | Paginated orders with status, date and amount filters |
| GET | `/api/v1/support-tickets` | Paginated ticket queue |
| POST | `/api/v1/sql/ask` | Natural-language question → validated SQL → rows → explanation |
| GET | `/api/v1/sql/history` | Recent agent runs, including refusals |
| GET | `/api/v1/sql/schema` | Approved tables, join paths and active limits |
| POST | `/api/v1/knowledge/upload` | Upload and index a PDF, DOCX or TXT document |
| GET | `/api/v1/knowledge/documents` | Indexed documents with processing status |
| DELETE | `/api/v1/knowledge/documents/{id}` | Remove a document and its vectors |
| POST | `/api/v1/knowledge/ask` | Question answered from retrieved excerpts, with citations |
| GET | `/api/v1/knowledge/history` | Recent knowledge questions and how they were grounded |
| GET | `/api/v1/knowledge/config` | Active embedding backend, vector store and limits |

Full reference with query parameters and payloads: [`docs/api.md`](docs/api.md).

Revenue counts orders with status `paid`, `shipped` or `delivered`, and always
comes from `orders.total_amount` — never from joining line items, which would
multiply an order by its number of lines. Money is returned as a fixed-point
string so totals do not drift through floats.

## Tests and checks

```bash
cd backend
uv run pytest                                  # unit tests; database tests are skipped
uv run ruff check .
uv run mypy

TEST_DATABASE_URL=postgresql+asyncpg://insightflow:<password>@127.0.0.1:5432/insightflow_test \
TEST_QDRANT_URL=http://127.0.0.1:6333 \
  uv run pytest                                # unit + PostgreSQL + Qdrant integration

cd ../frontend
npm run build                                  # typecheck + production build
```

The PostgreSQL-backed suite runs the real Alembic migrations (upgrade, downgrade,
drift check), truncates and re-seeds the dataset, and asserts analytics results
against an independent calculation over the generated rows. The SQL agent adds
three layers of coverage: guard tests that need no database (valid, destructive,
stacked, unauthorized, system-catalogue and function cases), workflow tests with a
scripted provider (routing, one repair attempt, trace), and API tests against the
seeded database including a real statement timeout and an execution error.

The knowledge base adds four: extraction tests over real PDF, DOCX and TXT bytes
(including wrong magic bytes, binary text, oversized and empty files), chunking
tests (size, overlap, page boundaries), contract tests for the Gemini embedding
and Qdrant REST clients through `httpx.MockTransport`, and end-to-end tests where
a real document is uploaded, embedded, retrieved and cited. `TEST_QDRANT_URL`
enables two further tests that run against a live Qdrant instance, each creating
and removing its own collection. Create the test database once:

```bash
docker compose exec postgres createdb -U insightflow insightflow_test
```

## Environment notes (this workstation)

Docker Desktop was not running and port 5432 was already occupied by a local
PostgreSQL 18 service, so the milestones were verified against a separate loopback
cluster started from the installed binaries on **port 55432**, with `insightflow`
and `insightflow_test` databases. Qdrant 1.20.3 was run from its Windows release
binary on **port 6333** with its storage in a temp directory. `docker compose
config` still validates the Compose file. On a machine with Docker available, the
Quickstart above is the supported path and nothing else changes.

## Engineering rules applied here

1. **Configuration only through typed settings.** No `os.environ` in business code,
   no secret in the bundle.
2. **One error envelope** (`{error: {code, message, request_id, details}}`) for every
   failure, with a correlation id echoed in `X-Request-ID`.
3. **Read-only SQL only** for model-generated queries, enforced three times over:
   a SQLGlot AST guard, a `READ ONLY` transaction with `statement_timeout`, and a
   `SELECT`-only database role. Destructive statements are never executed, and a
   blocked statement is shown in the UI together with the reason.
4. **Grounded answers.** A citation can only point at a retrieved, stored chunk;
out-of-range citation numbers are discarded, and an answer without a surviving
citation is returned ungrounded with no citations. With no chunk above the
threshold the model is not called.
5. **Human approval before external actions**; agents can only propose them.
6. **Honest status.** `/api/health/ready` reports `llm_configured` from real
   credentials; the UI shows "not configured" instead of inventing answers.
7. **Architecture decisions documented** in `docs/adr/`.

## Documentation

- [Architecture](docs/architecture.md)
- [API reference](docs/api.md)
- [Roadmap](docs/roadmap.md)
- [Decision records](docs/adr/)
