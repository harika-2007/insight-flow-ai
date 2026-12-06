# API reference (v1)

Base path: `/api/v1`. Interactive documentation: <http://127.0.0.1:8000/docs>,
OpenAPI JSON: `/api/openapi.json`.

Business-data endpoints are read-only. The only writes are the SQL agent's own
history and the knowledge base (document upload and deletion). Every failure uses
the envelope described in [ADR-0005](adr/0005-error-envelope-and-contracts.md):

```json
{"error": {"code": "validation_error", "message": "...", "request_id": "...", "details": [...]}}
```

Money fields are fixed-point strings (`"139575.50"`), never floats. Percentages
are fractions (`0.4422`).

## Pagination

List endpoints share one envelope:

```json
{
  "items": [],
  "pagination": {
    "page": 1, "page_size": 20, "total": 200,
    "pages": 10, "has_next": true, "has_previous": false
  }
}
```

`page` is 1-based, `page_size` is capped at 100.

## Analytics

### `GET /analytics/overview`

Headline metrics plus status distributions. Revenue counts orders with status
`paid`, `shipped` or `delivered`.

```json
{
  "company": "NovaMart",
  "currency": "USD",
  "latest_order": "2026-06-29T14:16:00Z",
  "metrics": {
    "total_revenue": "139575.50",
    "paid_orders": 164,
    "total_orders": 200,
    "total_customers": 50,
    "total_products": 20,
    "average_order_value": "851.07",
    "revenue_per_customer": "2791.51",
    "total_support_tickets": 50,
    "open_support_tickets": 24
  },
  "orders_by_status": [{"status": "paid", "count": 78}],
  "support_tickets_by_status": [{"status": "resolved", "count": 17}]
}
```

`average_order_value` = total revenue ÷ paid orders. `open_support_tickets`
counts `open` and `in_progress`.

### `GET /analytics/revenue`

| Query | Type | Default | Notes |
| --- | --- | --- | --- |
| `months` | int 1–36 | 12 | Window ends at the latest month with revenue. |

Returns a continuous series (months without revenue are `"0.00"`), ordered
oldest first, with `window.start` / `window.end` as `YYYY-MM`.

```json
{
  "currency": "USD",
  "granularity": "month",
  "window": {"start": "2025-07", "end": "2026-06"},
  "points": [
    {"period": "2025-07", "revenue": "10585.00", "orders": 13, "average_order_value": "814.23"}
  ],
  "total_revenue": "108797.00",
  "paid_orders": 126
}
```

(Values above are the real response for the seeded dataset with `months=12`.)

### `GET /analytics/top-products`

| Query | Type | Default |
| --- | --- | --- |
| `limit` | int 1–20 | 5 |

Products are ordered by item revenue (`quantity × order_items.unit_price`, paid
orders only). `by_category` always covers every category and includes its share
of item revenue.

### `GET /analytics/customer-segments`

`items` is ordered by customer count (then a stable segment order) and includes
`customer_count`, `share`, `revenue` and `average_revenue_per_customer`.

## Records

### `GET /customers`

| Query | Notes |
| --- | --- |
| `search` | Case-insensitive match on name, email or city. |
| `city`, `segment` | Exact match (city is case-insensitive). |
| `sort` | `full_name`, `city`, `registration_date`, `created_at`. |
| `order` | `asc` or `desc`. Default: `registration_date desc`. |
| `page`, `page_size` | Pagination. |

### `GET /products`

| Query | Notes |
| --- | --- |
| `search` | Matches name or description. |
| `category` | Case-insensitive exact match. |
| `min_price`, `max_price` | Inclusive bounds on `unit_price`. |
| `in_stock` | `true` → stock > 0, `false` → stock = 0. |
| `sort` | `name`, `category`, `unit_price`, `stock_quantity`, `created_at`. Default `name asc`. |

### `GET /orders`

| Query | Notes |
| --- | --- |
| `customer_id` | Exact customer. |
| `status` | `pending`, `paid`, `shipped`, `delivered`, `cancelled`, `refunded`. |
| `date_from`, `date_to` | Inclusive UTC calendar dates. |
| `min_total`, `max_total` | Inclusive bounds on `total_amount`. |
| `sort` | `order_date`, `total_amount`, `created_at`. Default `order_date desc`. |

Each order includes `customer_name`, so a table needs no follow-up request.

### `GET /support-tickets`

| Query | Notes |
| --- | --- |
| `customer_id`, `status`, `priority`, `category` | Exact filters. |
| `search` | Case-insensitive subject match. |
| `sort` | `created_at`, `status`, `priority`. Default `created_at desc`. |

Each ticket includes `customer_name`.

## SQL intelligence

Natural-language questions become validated, read-only SQL. The workflow and its
enforcement are described in [ADR-0009](adr/0009-sql-agent-workflow.md).

### `POST /sql/ask`

```json
{"question": "How many orders do we have per status?"}
```

`question` is 3–500 characters. The response carries the question, the intent, the
guard's verdict, the rows, timings, the explanation, a chart hint and the measured
per-node trace. Numbers below come from the seeded dataset.

```json
{
  "question": "How many orders do we have per status?",
  "intent": "data_question",
  "status": "succeeded",
  "sql": "SELECT status, COUNT(*) AS orders FROM orders GROUP BY status ORDER BY orders DESC LIMIT 101",
  "validation": {
    "status": "valid",
    "statement_type": "SELECT",
    "tables": ["orders"],
    "issues": []
  },
  "result": {
    "columns": ["status", "orders"],
    "rows": [["paid", 78], ["delivered", 64]],
    "row_count": 6,
    "truncated": false
  },
  "execution_duration_ms": 12.4,
  "explanation": "Paid and delivered orders make up most of the book.",
  "chart": {"type": "bar", "x_axis": "status", "y_axis": ["orders"]},
  "trace": [
    {"node": "classify_intent", "status": "completed", "duration_ms": 812.1,
     "detail": "data_question"}
  ],
  "created_at": "2026-12-06T09:40:00Z"
}
```

| `status` | Meaning | `result` |
| --- | --- | --- |
| `succeeded` | The guard accepted the statement and it ran | Rows |
| `rejected` | Every generated statement failed the guard | `null` |
| `out_of_scope` | Not a business-data question; no SQL generated | `null` |
| `failed` | A failure was recorded; the HTTP error carries the detail | `null` |

A rejected statement is returned with `200` and `validation.issues`, each with a
stable `code` (`forbidden_statement`, `multiple_statements`, `unauthorized_table`,
`system_catalog`, `forbidden_function`, `into_clause`, `locking_clause`,
`syntax_error`). When the row limit cuts the result short, `truncated` is `true`
and `row_count` equals the applied limit.

### `GET /sql/history`

| Query | Notes |
| --- | --- |
| `limit` | 1–50, default 10. |

Returns `{items, total}`, newest first. Each item carries the question, status,
intent, SQL, row count, duration, explanation, chart type and error code.

### `GET /sql/schema`

The approved catalogue: tables with typed columns and descriptions, join paths,
and the active limits (`default_row_limit`, `max_rows`, `statement_timeout_ms`,
`read_only_role`). `read_only_role` is `true` only when `SQL_DATABASE_URL` points
at a dedicated connection.

## Knowledge intelligence

Documents are parsed, chunked, embedded and stored; questions are answered only
from retrieved chunks, and citations are rebuilt from those chunks. The design is
described in [ADR-0010](adr/0010-rag-knowledge-base.md).

### `POST /knowledge/upload`

`multipart/form-data` with one `file` field: PDF, DOCX or TXT, up to
`KNOWLEDGE_MAX_UPLOAD_BYTES` (10 MiB by default).

```bash
curl -F "file=@handbook.pdf;type=application/pdf" \
  http://127.0.0.1:8000/api/v1/knowledge/upload
```

```json
{
  "id": 1,
  "filename": "nova-handbook.pdf",
  "content_type": "application/pdf",
  "byte_size": 972,
  "checksum": "b3f3cf9527d994c9a587ba902b54d3f5a13f83716b84b540c04fa586070d1a56",
  "status": "ready",
  "page_count": 2,
  "chunk_count": 2,
  "char_count": 111,
  "embedding_provider": "gemini",
  "embedding_model": "gemini-embedding-001",
  "error_code": null,
  "error_message": null,
  "created_at": "2026-12-06T10:28:33.404396Z",
  "processed_at": "2026-12-06T10:28:35.600297Z"
}
```

The response always describes the stored row.

| Situation | Status | `code` |
| --- | --- | --- |
| Extension not PDF/DOCX/TXT, or bytes do not match it | 415 | `unsupported_file_type` |
| Larger than the configured limit | 413 | `file_too_large` |
| Identical bytes already stored (checksum) | 409 | `duplicate_document` |
| No extractable text / whitespace only | 422 | `empty_document` |
| Parser could not read the file | 422 | `document_extraction_failed` |
| Embedding provider failed (row kept, `status: failed`) | 502 | `embedding_provider_error` |
| Vector store unavailable (row kept, `status: failed`) | 503 | `vector_store_unavailable` |

A duplicate returns the existing id in `error.details.document_id`.

### `GET /knowledge/documents`

| Query | Notes |
| --- | --- |
| `limit` | 1–100, default 50. |

Returns `{items, total, ready_count}`, newest first. Each item carries the counts,
status (`processing`, `ready`, `failed`), embedding backend and, for a failure,
`error_code` and `error_message`.

### `DELETE /knowledge/documents/{id}`

Removes the document's vectors and then its row. `404 not_found` when the id does
not exist. The response reports how many vectors were removed:

```json
{"document_id": 3, "deleted": true, "vectors_deleted": 1, "filename": "nova-support.docx"}
```

If the vector store is unreachable the metadata is still deleted (the row is what
the list reads) and the failure is logged.

### `POST /knowledge/ask`

```json
{"question": "What is the warranty period for hardware?", "top_k": 5}
```

`question` is 3–500 characters; `top_k` is optional (1–20, capped by
`KNOWLEDGE_MAX_TOP_K`). The response below is a real one from the running stack
with a Gemini key, Gemini embeddings and Qdrant.

```json
{
  "question": "What is the warranty period for hardware?",
  "status": "answered",
  "answer": "The warranty period for hardware is 24 months from the date of delivery [1].",
  "grounded": true,
  "citations": [
    {
      "number": 1,
      "document_id": 1,
      "document_name": "nova-handbook.pdf",
      "page_number": 2,
      "chunk_index": 1,
      "score": 0.8321,
      "excerpt": "The warranty period for hardware is 24 months from delivery."
    }
  ],
  "source_count": 4,
  "top_score": 0.8321,
  "embedding_provider": "gemini",
  "embedding_model": "gemini-embedding-001",
  "vector_backend": "qdrant",
  "model": "gemini-3.5-flash-lite",
  "retrieval_duration_ms": 954.05,
  "generation_duration_ms": 3822.98,
  "total_duration_ms": 4778.09,
  "trace": [
    {"node": "embed_question", "status": "completed", "duration_ms": 880.01,
     "detail": "768 dimensions · gemini"},
    {"node": "retrieve_chunks", "status": "completed", "duration_ms": 74.04,
     "detail": "4 chunks from 3 documents"},
    {"node": "generate_answer", "status": "completed", "duration_ms": 3822.98,
     "detail": "1 citation(s) · gemini-3.5-flash-lite"}
  ],
  "created_at": "2026-12-06T10:36:11Z"
}
```

| `status` | Meaning | `citations` |
| --- | --- | --- |
| `answered` | The model answered from retrieved chunks and cited at least one | 1–6 |
| `insufficient_sources` | Chunks were retrieved but do not support an answer | `[]` |
| `no_sources` | Nothing passed the similarity threshold; the model was not called | `[]` |
| `failed` | A provider or retrieval failure; the HTTP error carries the detail | — |

Citation numbers outside the retrieved range are discarded, and `citations` is
empty whenever `grounded` is `false`. Document names, pages and excerpts always
come from stored chunks, never from the model's reply.

`503 llm_not_configured` is returned when no provider credential exists; upload
and listing keep working.

### `GET /knowledge/history`

| Query | Notes |
| --- | --- |
| `limit` | 1–50, default 10. |

Returns `{items, total}`, newest first, with the question, status, answer,
`grounded`, citation and source counts, top score, duration, embedding backend and
`error_code`.

### `GET /knowledge/config`

States what is actually running: `llm_configured`, the embedding provider, model,
dimensions and whether it is semantic, the vector store backend, persistence and
collection, and the active limits (`max_upload_bytes`, `chunk_size`,
`chunk_overlap`, `default_top_k`, `max_top_k`, `score_threshold`).

## Error behaviour

| Situation | Status | `code` |
| --- | --- | --- |
| Invalid page, sort field, enum or date | 422 | `validation_error` |
| Unknown route | 404 | `not_found` |
| No database configured | 503 | `database_unavailable` |
| No LLM credential configured | 503 | `llm_not_configured` |
| Provider failed, timed out or returned unusable output | 502 | `llm_provider_error` |
| PostgreSQL rejected a validated statement | 422 | `sql_execution_failed` |
| Statement exceeded `SQL_STATEMENT_TIMEOUT_MS` | 504 | `sql_timeout` |
| Upload type/size/duplicate/empty document | 415 / 413 / 409 / 422 | `unsupported_file_type`, `file_too_large`, `duplicate_document`, `empty_document` |
| Embedding provider failed | 502 | `embedding_provider_error` |
| Vector store missing or unreachable | 503 | `vector_store_not_configured`, `vector_store_unavailable` |
| Document could not be indexed | 500 | `knowledge_ingestion_failed` |
| Unexpected failure | 500 | `internal_error` |

A statement that fails the read-only guard is not an HTTP error: `/sql/ask`
returns `200` with `validation.status = "rejected"` so the UI can show exactly
what was refused and why.

Every response — success or failure — carries `X-Request-ID`, and the error body
repeats it so a UI message can be traced to a log line.
