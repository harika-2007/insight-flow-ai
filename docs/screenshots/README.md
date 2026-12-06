# Visuals

All images here are real captures of the running InsightFlow AI application
against the seeded NovaMart dataset. Nothing is a mock-up, a stock photo or
invented data.

| File | Page | What it shows |
| --- | --- | --- |
| `dashboard.png` | `#/` (Overview) | KPI tiles (revenue $139,575.50, 164 paid orders, $851.07 AOV, 50 customers), monthly revenue trend, customer segment donut, top products and revenue by category, support ticket distribution, six most recent orders, runtime status read from `/api/health/ready` |
| `sql-intelligence.png` | `#/sql` (SQL Intelligence) | Question "Which cities generate the most revenue?", natural-language answer, execution 55 ms, 12 rows, validation **valid**, the generated `SELECT` over `customers`/`orders`, the result table, a bar chart and the six-step processing trace |
| `knowledge-intelligence.png` | `#/knowledge` (Knowledge Intelligence) | Upload panel, three indexed documents, the question "What is the warranty period for hardware?", the grounded answer (24 months), the citation to `nova-handbook.pdf` page 2 with 0.83 similarity, and the pipeline configuration panel reporting `gemini` embeddings and the `qdrant` store |

Diagrams are not stored as images: the system architecture and both AI
pipelines are [Mermaid](https://mermaid.js.org/) blocks inside the root
[`README.md`](../../README.md), so GitHub renders them natively and they stay
editable as text.

## Re-capturing

The screenshots were taken from the live stack (API on `127.0.0.1:8000`, Vite on
`127.0.0.1:5173`, PostgreSQL, Qdrant) at a 1440 px wide viewport, full page.
To refresh them:

1. Start the stack and seed the data (`uv run alembic upgrade head`,
   `uv run python -m scripts.seed`).
2. Load `#/`, `#/sql` and `#/knowledge`; on the SQL page ask an example
   question and on the Knowledge page upload at least one document before
   asking, so the answer cards have real content.
3. Capture the full page at 1440 px width and save over the files above.

`knowledge-intelligence.png` also contains two `Failed` history rows from an
earlier run against a retired model name; they are kept because the history
endpoint reports real runs, including failures.
