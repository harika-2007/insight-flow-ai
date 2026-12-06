"""Test doubles for the AI layer.

The workflow is tested with a scripted provider, never a live model: assertions
then describe the graph's behaviour rather than a vendor's output. Payloads are
real JSON strings so parsing, repair and rejection paths are exercised exactly as
they are in production.
"""

from __future__ import annotations

import json
from typing import Any

from app.ai.provider import LLMRequest, LLMResponse, LLMUsage
from app.sql_guard.executor import ExecutionOutcome
from app.sql_guard.validator import ValidatedQuery

DEFAULT_SQL = (
    "SELECT status, COUNT(*) AS orders FROM orders GROUP BY status ORDER BY orders DESC"
)


def default_payload(step: str) -> dict[str, Any]:
    """A plausible answer for each workflow step."""
    if step == "classify_intent":
        return {
            "intent": "data_question",
            "requires_sql": True,
            "reason": "Counts orders per status.",
        }
    if step == "generate_sql":
        return {"sql": DEFAULT_SQL, "reasoning": "Aggregate orders by status."}
    if step == "summarize_results":
        return {
            "answer": "Delivered and paid orders make up most of the book.",
            "chart_type": "bar",
        }
    if step == "answer_question":
        return {
            "answer": "The documents state the answer in the first source [1].",
            "citations": [1],
            "grounded": True,
        }
    return {}


class ScriptedProvider:
    """Return queued payloads per workflow step.

    The last payload for a step repeats, so a repair loop does not run out of
    script. ``calls`` records the order in which steps were invoked.
    """

    name = "scripted"

    def __init__(
        self,
        script: dict[str, list[dict[str, Any] | str]] | None = None,
        *,
        model: str = "scripted-model",
    ) -> None:
        self._model = model
        self._script = {key: list(value) for key, value in (script or {}).items()}
        self.calls: list[str] = []
        self.requests: list[LLMRequest] = []

    @property
    def model(self) -> str:
        return self._model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        step = request.metadata.get("step", "")
        self.calls.append(step)
        self.requests.append(request)
        queue = self._script.get(step) or [default_payload(step)]
        payload = queue.pop(0) if len(queue) > 1 else queue[0]
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return LLMResponse(text=text, model=self._model, usage=LLMUsage())


class StubExecutor:
    """Executor double that records the validated query instead of running it."""

    def __init__(
        self,
        outcome: ExecutionOutcome | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.outcome = outcome or ExecutionOutcome(
            columns=("status", "orders"),
            rows=(("paid", 78), ("delivered", 64)),
            row_count=2,
            truncated=False,
            duration_ms=4.2,
        )
        self._error = error
        self.queries: list[ValidatedQuery] = []

    async def execute(self, query: ValidatedQuery) -> ExecutionOutcome:
        self.queries.append(query)
        if self._error is not None:
            raise self._error
        return self.outcome
