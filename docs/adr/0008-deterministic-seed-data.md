# ADR-0008 — Deterministic, explicit demonstration dataset

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

Analytics and, later, AI answers are only credible if the data behind them is
stable enough to reason about. Tests also need known totals. At the same time, a
seed that runs at application startup would quietly rewrite production data and
make deployments unpredictable.

## Decision

1. **Fixed generator seed.** `app/db/seed.py` uses `random.Random(20260601)` and
   fixed name/city/product pools, so the same ids, dates, amounts and totals are
   produced on every machine and every run.
2. **Explicit command only.** Seeding runs as
   `uv run python -m scripts.seed` (optionally `--reset`). Nothing in `main.py`
   or the container command calls it; migrations create the schema, the operator
   loads data.
3. **Idempotent upsert.** Rows are inserted with `ON CONFLICT (id) DO UPDATE`
   except for `created_at`, which records when a row first appeared. Re-running
   the command changes no business value, and identity sequences are advanced
   past the seeded ids so later inserts cannot collide.
4. **Business invariants inside the data.** Every `orders.total_amount` equals the
   sum of its line items, every order has at least one line, orders never predate
   their customer's registration, and every address uses the reserved
   `novamart.example` domain. Tests assert each of these rules against the
   database after seeding.
5. **Only PostgreSQL.** Seeding and migration tests run against a real
   PostgreSQL database (`TEST_DATABASE_URL`), because the dataset upsert,
   `TRUNCATE ... RESTART IDENTITY` and analytics SQL all rely on PostgreSQL
   behaviour that SQLite would not reproduce.

## Consequences

- Tests can assert exact totals ($139,575.50 revenue, 164 paid orders) and still
  read as independent calculations over the generated rows.
- Changing the seed constant or a pool is a dataset change: it needs a migration
  or a documented reset, not an edit that silently rewrites fixtures.
- The dataset is small (50 customers, 20 products, 200 orders, 379 items, 50
  tickets) and stays in git as code, so a demo is one command away from a clean
  state.
