# ADR-0003 — Configurable LLM provider layer

- **Status:** Accepted (interface to be implemented in Milestone 2)
- **Date:** 2026-12-06

## Context

Gemini is the initial provider, but model availability, pricing and data-residency
requirements change. Calling the vendor SDK from business logic would spread
vendor-specific types, retry behaviour and error handling across the codebase, and
would make tests depend on a live API.

## Decision

All model access goes through a provider protocol owned by the application:

- `LLM_PROVIDER` selects the implementation (currently only `gemini` is allowed by
  settings validation).
- The protocol exposes typed request/response objects (messages, model id,
  temperature, token usage, finish reason) that contain no vendor types.
- Provider errors are translated to `LLMProviderError` (`502 llm_provider_error`),
  so callers never branch on vendor error codes.
- Configuration is validated: `llm_configured` is derived from the presence of a
  real credential, and AI features report as disabled without one.

## Consequences

- Business logic and LangGraph nodes remain provider-agnostic and unit-testable
  with a fake implementation of the protocol.
- Adding a second provider is a new module plus a settings value, not a refactor.
- The abstraction must stay thin: no feature that only one provider supports may
  leak into shared types.
