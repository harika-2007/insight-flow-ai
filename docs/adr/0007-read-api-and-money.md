# ADR-0007 — Read API: versioned routes, offset pagination, decimal money

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

The dashboard needs business records and aggregates from PostgreSQL. Several
teams (and later the AI tools) will read the same data, so the contract has to be
stable, documented and unambiguous about money. Two failure modes were likely:
money rendered as JSON floats (cent-level drift in the browser) and revenue
counted twice because an order was joined to its line items.

## Decision

1. **Versioned resource paths.** Business endpoints live under `/api/v1`; the
   unversioned `/api/health/*` probes stay stable for infrastructure.
2. **One pagination envelope.** Every list returns
   `{ "items": [...], "pagination": { page, page_size, total, pages, has_next, has_previous } }`.
   Offset pagination is enough for a 200-row demo dataset and is trivially
   consumable by a table; a cursor can be added later without changing the
   envelope's meaning.
3. **Money is a fixed-point string.** `Decimal` columns are serialised as
   `"139575.50"`, not `139575.5`. Clients format for display and never compute a
   total from a float.
4. **Revenue is defined once.** `REVENUE_ORDER_STATUSES` (paid, shipped,
   delivered) lives next to the enums. Order-level totals come from
   `orders.total_amount`; line-item joins are used only for product and category
   breakdowns, where one row per sold unit is the intended grain. The two grains
   are never mixed, so an order with three lines cannot be counted three times.
5. **Filters are validated models.** Query filters are Pydantic models bound with
   `Query()`, so an invalid sort field or enum returns the standard
   `validation_error` envelope (422) before a session is opened.

## Consequences

- The frontend mirrors the contracts by hand for now (ADR-0005); OpenAPI is the
  source and generation is scheduled in Milestone 7.
- Percentages are rounded to four decimals and expressed as fractions
  (`0.4422`), not percentages, so clients choose the display format.
- Analytics responses name their currency (`"USD"`) but store currency-free
  numerics; multi-currency support would need a per-order currency, which this
  demo dataset deliberately does not model.
