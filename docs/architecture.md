# InsightFlow AI — Architecture

**Status:** Milestone 3 (Knowledge Intelligence / RAG). This document describes
the target architecture and marks precisely what exists today.

## 1. Purpose

InsightFlow AI is an autonomous enterprise intelligence platform: business users
ask questions about company data in natural language, and the platform answers
with retrieval-grounded analysis, guarded SQL over a read-only replica, and
proposals for external actions that a human must approve.

The demonstration dataset belongs to **NovaMart**, a fictional retailer whose
customers, products, orders and support tickets give the platform something real
to analyse.

## 2. System context

```mermaid
flowchart LR
    U[Analyst / operator] -->|HTTPS| W[React SPA<br/>Vite + TypeScript]
    W -->|/api JSON| A[FastAPI<br/>application service]
    A --> R[Read services<br/>records + analytics]
    R --> P[(PostgreSQL<br/>business data)]
    A --> Q[(Qdrant<br/>document embeddings)]
    A --> L[LLM provider layer<br/>Gemini]
    A --> G[LangGraph<br/>agent orchestration]
    G --> L
    G --> Q
    G -->|guarded, read-only| P
    A --> H[Approval + audit store]
```

Two deployable units: the static SPA and the API. Both are containerised and
described by one Compose file for local development.

## 3. Why a modular monolith

The platform is built by one team, has one domain and one database. Splitting
into services now would add network failure modes, deployment overhead and
distributed tracing cost without any scaling benefit. Instead the backend is
strictly layered, so any module could be extracted later without rewriting
business logic.

| Layer | Responsibility | May depend on |
| --- | --- | --- |
| `api/` | HTTP routing, query/response schemas, status codes | `services/`, `schemas/` |
| `services/` | Business use cases: revenue rules, pagination arithmetic, mapping | `repositories/`, `db/` |
| `repositories/` | SQL construction and aggregation; no HTTP, no policy | `models/`, `schemas/filters` |
| `models/` | SQLAlchemy 2.0 typed ORM models and domain enums | `db/base` |
| `ai/` | Provider abstraction, prompt building, orchestration entry points | provider SDKs (only here) |
| `knowledge/` | Validation, extraction, chunking, embeddings, retrieval, prompts | Qdrant, `ai/` provider protocol |
| `sql_guard/` | Statement validation and read-only execution | `db/` |
| `db/` | Engine, sessions, declarative base, seed command support | — |
| `core/` | Configuration, logging, errors, middleware, constants | — |

Rules enforced by review:

- Routers never touch the ORM session directly for business rules; they call a
  service.
- Revenue definitions and rounding live in `services/`, not in SQL strings.
- Business logic never imports a vendor LLM SDK; it depends on the provider
  protocol in `ai/providers/`.
- No module reads `os.environ`; settings come from `core.config.Settings`.

## 4. Request flows (implemented)

### 4.1 SQL agent

1. Client posts `{question}` to `POST /api/v1/sql/ask`.
2. The service builds a LangGraph run with the provider, guard and executor.
3. `classify_intent` asks the provider whether the question is answerable from
   business data; non-data questions end with an explanation and no SQL.
4. `retrieve_schema` selects approved tables deterministically from the question
   and renders them, with join paths and business rules, into the prompt.
5. `generate_sql` asks for one `SELECT` statement.
6. `validate_sql` parses it with SQLGlot and applies the read-only policy. A
   rejected statement is regenerated once with the rejection reason, then ends.
7. `execute_sql` runs the validated statement in a `READ ONLY` transaction with
   the statement timeout and row limit, on the dedicated read-only connection.
8. `summarize_results` turns the rows into a short explanation plus a chart hint;
   the API derives the chart axes from the actual columns.
9. The run — including refusals and execution failures — is stored in
   `sql_query_history`, and the response carries the per-node trace.

```mermaid
flowchart LR
    C[classify_intent] -->|data question| S[retrieve_schema]
    C -->|otherwise| E[END]
    S --> G[generate_sql]
    G --> V[validate_sql]
    V -->|valid| X[execute_sql]
    V -->|rejected, attempt left| G
    V -->|rejected, no attempts left| E
    X --> U[summarize_results] --> E
```

### 4.2 Knowledge base

1. Client posts a file to `POST /api/v1/knowledge/upload`.
2. The upload is read in bounded chunks, so an oversized file is rejected
   (`413`) before it is buffered. Extension, magic bytes, zip expansion and
   decodability are checked next.
3. Text is extracted per page (PDF), per paragraph/table (DOCX) or decoded (TXT),
   then normalised: Unicode NFKC, CRLF collapsed, control characters removed,
   runs of whitespace squeezed.
4. The SHA-256 checksum is compared with stored documents; identical bytes are
   `409 duplicate_document` with the existing id.
5. The document row is inserted as `processing`, then chunked with overlap.
   Chunks never cross a page boundary, so a page citation is exact.
6. Chunks are embedded in batches and upserted into Qdrant with a payload
   carrying the document id, name, page, chunk index and text. The row becomes
   `ready`, or `failed` with the error code if embedding/storage failed.
7. A question is embedded with the retrieval task type, searched with a
   similarity threshold and resolved into citable chunks (malformed payloads are
   dropped).
8. If nothing is retrieved the model is not called (`no_sources`). Otherwise the
   model sees only the numbered excerpts and replies with
   `{answer, citations, grounded}`.
9. Citation numbers are validated against the retrieved range and every citation
   is rebuilt from the stored chunk. If the model declines grounding, or no
   citation survives, the answer is `insufficient_sources` with no citations.
10. The run is stored in `knowledge_query_history` with its citation and source
    counts, top score, duration and embedding backend.

```mermaid
flowchart LR
    F[upload] --> V[validate] --> X[extract] --> K[chunk]
    K --> E[embed] --> Q[(Qdrant)]
    A[question] --> EQ[embed query] --> S[search Qdrant]
    S -->|nothing above threshold| N[no_sources]
    S -->|chunks| G[generate from excerpts]
    G --> C[rebuild citations from chunks] --> R[answered / insufficient_sources]
```

Conversation memory and approval-gated external actions are not part of these
flows yet; they are listed in the roadmap.

## 5. Safety model

These are product requirements, not implementation details:

1. **Read-only SQL (implemented).** Three independent layers: the SQLGlot guard
   (single `SELECT`, approved tables only, no system catalogues, no writes), a
   `READ ONLY` transaction with `SET LOCAL statement_timeout`, and a dedicated
   `SQL_DATABASE_URL` role holding `SELECT` only. The guard also injects a row
   limit (`SQL_DEFAULT_ROW_LIMIT`, max `SQL_MAX_ROWS`). A refusal is returned as
   `200` with `validation.status = "rejected"`, never executed.
2. **Human approval gate (planned).** External side effects will require an
   approval record with actor, timestamp, payload hash and decision. Missing
   approval raises `ApprovalRequiredError` (`409 approval_required`).
3. **No fabricated capability.** Endpoints report `llm_configured` from the
   presence of a real credential. Nothing returns canned model output.
4. **Secrets.** Keys live in environment variables only, typed as `SecretStr`, so
   they cannot appear in logs, `repr()` output or API payloads.
5. **Read-only business data.** No `/api/v1` endpoint writes business rows; the
   only writes are the agents' own history and knowledge documents.
6. **Grounded answers (implemented).** A knowledge answer cites only chunks that
   were retrieved and stored: the model's document names, pages and quotes are
   discarded, out-of-range citation numbers are dropped, and an answer without a
   surviving citation is reported as `insufficient_sources` with no citations.
   With no chunk above the similarity threshold the model is not called at all.
7. **Upload validation (implemented).** Extension allow-list, streaming size cap,
   magic-byte checks, zip-expansion cap, NUL-byte rejection, basename-only
   filenames and a unique content checksum.
8. **Honest capability reporting (implemented).** `/knowledge/config` reports the
   embedding backend (`gemini` or the lexical `local-hash`) and the vector store
   (`qdrant` or the non-persistent `memory`), and the UI states the consequence.

## 6. Data model

Five tables, created by the first Alembic revision. All primary keys are integer
identities, all timestamps are `timestamptz`, all money is `numeric(10,2)` or
`numeric(12,2)`.

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    CUSTOMERS ||--o{ SUPPORT_TICKETS : raises
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : "sold as"

    CUSTOMERS {
        int id PK
        string full_name
        string email UK
        string city
        date registration_date
        string customer_segment
        timestamptz created_at
    }
    PRODUCTS {
        int id PK
        string name
        string category
        text description
        numeric unit_price
        int stock_quantity
        timestamptz created_at
    }
    ORDERS {
        int id PK
        int customer_id FK
        timestamptz order_date
        string status
        numeric total_amount
        timestamptz created_at
    }
    ORDER_ITEMS {
        int id PK
        int order_id FK
        int product_id FK
        int quantity
        numeric unit_price
    }
    SUPPORT_TICKETS {
        int id PK
        int customer_id FK
        string subject
        string category
        string priority
        string status
        timestamptz created_at
    }
```

Design choices worth knowing:

- **Enums are `VARCHAR` + `CHECK`, not native PostgreSQL enums.** Adding a value
  later is a normal constraint change instead of an `ALTER TYPE` that cannot run
  inside some transactions. Values are lowercase snake_case, so storage, JSON and
  the TypeScript unions all match.
- **`order_items.unit_price` is a snapshot.** Historical revenue never changes
  when a catalogue price changes.
- **`order_items` is unique on `(order_id, product_id)`**, so one line per product
  per order and no accidental duplicate revenue.
- **Cascade rules follow ownership.** Deleting a customer cascades to orders and
  tickets; deleting an order cascades to its lines; a product referenced by an
  order line is protected by `ON DELETE RESTRICT`.
- **Indexes match the queries.** `orders (status, order_date)` and
  `orders (customer_id)`; `support_tickets (status, created_at)` and
  `(priority, status)`; `products (category, name)`; plus per-column indexes on
  the filterable fields.

### Internal agent tables

The second revision adds `sql_query_history`: one row per agent run with the
question, generated SQL, status, intent, row count, duration, explanation and
an error code. It is **not** part of the approved catalogue, is not rendered into
any prompt, and the read-only role is not granted access to it.

The fourth revision adds the knowledge base:

- `knowledge_documents` — filename, content type, byte size, unique SHA-256
  checksum, status (`processing`, `ready`, `failed`), page/chunk/character
  counts, embedding provider and model, error code and message, timestamps.
- `knowledge_query_history` — question, status, answer, `grounded`, citation and
  source counts, top similarity score, duration, embedding backend and error code.

Chunk text is **not** stored in PostgreSQL: the Qdrant payload is the single copy,
and citations are rendered from the payload returned with the search hit.

### Revenue semantics

`REVENUE_ORDER_STATUSES = (paid, shipped, delivered)` is defined once in
`models/enums.py`. Revenue is `SUM(orders.total_amount)` over those statuses.
Product and category breakdowns use `SUM(order_items.quantity * unit_price)` over
order lines belonging to the same statuses. The two grains are never joined
together for a total, so an order with three lines cannot be counted three times.

### Synthetic dataset

`app/db/seed.py` generates 50 customers, 20 products, 200 orders, 379 order items
and 50 support tickets from a fixed random seed. Names and emails are fictional
(`@novamart.example`). Orders span January 2025 to June 2026 with seasonal peaks,
six statuses and one to four lines each; every order total equals the sum of its
lines. The command is explicit and idempotent:

```bash
uv run python -m scripts.seed [--reset]
```

## 7. Contracts

Pydantic models are the single source of truth for request and response bodies.
FastAPI publishes OpenAPI at `/api/openapi.json`; the reference is
[`docs/api.md`](api.md). The frontend mirrors those types by hand in
`frontend/src/lib/api/types.ts`; a later milestone generates them from the
OpenAPI document, so a backend schema change fails the frontend typecheck.

Conventions:

- Business endpoints are versioned under `/api/v1`; health probes stay at
  `/api/health/*`.
- Lists return `{items, pagination}` with `page`, `page_size`, `total`, `pages`,
  `has_next`, `has_previous`.
- Money is serialised as a fixed-point string (`"139575.50"`); percentages as
  fractions (`0.4422`).
- Filters are Pydantic models bound with `Query()`, so invalid values return 422
  before a database session opens.

Every failure response uses one envelope:

```json
{"error": {"code": "unsafe_sql", "message": "…", "request_id": "…", "details": null}}
```

## 8. Observability

- JSON logs to stdout, one line per event, with `request_id`, `method`, `path`,
  `status_code` and `duration_ms`.
- Client-supplied `X-Request-ID` is honoured and always echoed back.
- `/api/health/live` — process liveness only.
- `/api/health/ready` — dependency checks; returns `503` when a configured
  dependency fails, `degraded` (200) when nothing is configured yet.

## 9. Configuration

All settings are declared once in `backend/app/core/config.py` and documented in
`.env.example`. Invalid configuration fails at startup, not at request time.
`DATABASE_URL` must use the async driver (`postgresql+asyncpg://`), and `CORS_ORIGINS`
accepts a JSON array or a comma-separated list. `REPORTING_CURRENCY` labels
monetary analytics and is presentation metadata only.

## 10. Implementation status

| Capability | Status |
| --- | --- |
| Typed settings, validation, secret handling | Implemented |
| JSON logging + request correlation | Implemented |
| Uniform error envelope + safety error types | Implemented |
| Async PostgreSQL engine, sessions, ping | Implemented |
| Liveness / readiness | Implemented |
| Alembic migrations (upgrade, downgrade, drift check) | Implemented |
| ORM models, indexes, constraints, relationships | Implemented |
| Deterministic, idempotent NovaMart seed | Implemented |
| Paginated read endpoints with filters and sorting | Implemented |
| Analytics: revenue, trends, products, segments, tickets | Implemented |
| React dashboard on live API data | Implemented |
| LLM provider protocol + Gemini implementation | Implemented |
| LangGraph SQL workflow (six nodes, one repair attempt) | Implemented |
| SQLGlot read-only guard + guarded executor + query history | Implemented |
| SQL Intelligence page (question, SQL, validation, results, chart, history) | Implemented |
| PDF/DOCX/TXT upload with validation, extraction and cleaning | Implemented |
| Configurable overlapping chunking, page-aware | Implemented |
| Embedding provider protocol (Gemini + deterministic lexical fallback) | Implemented |
| Qdrant collection bootstrap, upsert, search, deletion | Implemented |
| Grounded answers with citations rebuilt from retrieved chunks | Implemented |
| Knowledge Intelligence page (upload, status, documents, ask, citations, history) | Implemented |
| Conversation memory, agent routing across SQL and documents | Not started |
| Approval workflow, authentication, rate limiting | Not started |

## 11. Decision records

- [ADR-0001](adr/0001-record-architecture-decisions.md) — architecture decision process
- [ADR-0002](adr/0002-modular-monolith.md) — modular monolith with a separate SPA
- [ADR-0003](adr/0003-llm-provider-abstraction.md) — configurable LLM provider layer
- [ADR-0004](adr/0004-read-only-sql-and-approvals.md) — read-only SQL and human approval
- [ADR-0005](adr/0005-error-envelope-and-contracts.md) — error envelope and typed contracts
- [ADR-0006](adr/0006-design-system.md) — warm enterprise design system
- [ADR-0007](adr/0007-read-api-and-money.md) — versioned routes, pagination, decimal money
- [ADR-0008](adr/0008-deterministic-seed-data.md) — deterministic demonstration dataset
- [ADR-0009](adr/0009-sql-agent-workflow.md) — fixed LangGraph SQL workflow and its guard
- [ADR-0010](adr/0010-rag-knowledge-base.md) — RAG knowledge base with enforced citations
