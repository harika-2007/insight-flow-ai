# ADR-0001 — Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

This project is presented as a flagship engineering artefact. Reviewers need to
understand not only what was built, but why. Verbal context is lost between
sessions, and future changes can silently reverse a deliberate choice.

## Decision

Every decision that is expensive to reverse — data ownership, safety boundaries,
provider seams, contract strategy, visual language — is recorded as a numbered
ADR in `docs/adr/`. Each record states context, the decision, consequences and
status. Superseded records stay in place and link forward.

## Consequences

- Reviewers can audit the reasoning behind the architecture.
- Reversing a decision requires an explicit new ADR, which keeps the codebase
  honest.
- Small, local choices (naming, file placement) do not need an ADR.
