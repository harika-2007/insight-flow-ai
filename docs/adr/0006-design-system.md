# ADR-0006 — Warm enterprise design system

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

The product is a serious analytics tool for enterprise operators, and it should
not look like a generic developer dashboard. The brief explicitly excludes black,
navy, purple and bright green as primary interface colours.

## Decision

- **Palette:** warm ivory canvas (`#faf6ee`), beige surfaces (`#f3ebdd`), taupe for
  structure and secondary text, bronze (`#ac7440`) as the single accent, with muted
  sage and terracotta reserved for status. Ink (`#2e2723`) replaces black for text.
- **Tokens live in CSS** (`frontend/src/styles/index.css`, Tailwind v4 `@theme`)
  and are consumed as utilities (`bg-canvas`, `text-taupe-600`, `border-bronze-200`);
  no component hardcodes a hex value.
- **Typography:** one family (Inter with a system fallback) and a restrained scale;
  hierarchy comes from weight and spacing, not colour variety.
- **Components:** small primitives (`Card`, `Badge`, `Button`, `Icon`) compose the
  layout; every page states real state or explicitly labels planned capability.
- **Accessibility:** focus rings use the bronze accent on every interactive element;
  status is never conveyed by colour alone (it always has a text label).

## Consequences

- New screens stay visually consistent because colours and radii come from tokens.
- The palette is intentionally low-contrast at the extremes; body text must use
  `ink-700`/`ink-800` or `taupe-600` on light surfaces to keep AA contrast.
- Charts (Recharts, Milestone 5) must consume the same tokens rather than a default
  chart theme.
