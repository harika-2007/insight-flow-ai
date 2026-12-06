"""LangGraph nodes for the natural-language-to-SQL workflow.

Each node is a small, single-purpose async function. Nodes never execute SQL
themselves: generation returns text, validation decides, and only the executor
(with an already-validated statement) touches the database.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Final

from app.ai.agent.state import AgentState, AgentStep, AgentUpdate
from app.ai.json_reply import parse_json_object
from app.ai.prompts import (
    classify_prompt,
    generate_prompt,
    summarize_prompt,
    system_prompt,
)
from app.ai.provider import LLMMessage, LLMProvider, LLMRequest
from app.core.errors import LLMProviderError
from app.core.logging import get_logger
from app.sql_guard.catalog import render_schema_context, select_relevant_tables
from app.sql_guard.executor import ReadOnlyExecutor
from app.sql_guard.validator import SQLGuard

logger = get_logger(__name__)

NODE_CLASSIFY: Final = "classify_intent"
NODE_SCHEMA: Final = "retrieve_schema"
NODE_GENERATE: Final = "generate_sql"
NODE_VALIDATE: Final = "validate_sql"
NODE_EXECUTE: Final = "execute_sql"
NODE_SUMMARIZE: Final = "summarize_results"

INTENT_DATA: Final = "data_question"
INTENT_SCHEMA: Final = "schema_question"
INTENT_OUT_OF_SCOPE: Final = "out_of_scope"
VALID_INTENTS: Final = frozenset({INTENT_DATA, INTENT_SCHEMA, INTENT_OUT_OF_SCOPE})

VALID_CHART_TYPES: Final = frozenset({"bar", "line", "pie", "table"})

#: One initial attempt plus one repair attempt after a validation rejection.
MAX_GENERATION_ATTEMPTS: Final = 2


@dataclass(frozen=True, slots=True)
class AgentDependencies:
    """The collaborators a workflow run needs."""

    provider: LLMProvider
    guard: SQLGuard
    executor: ReadOnlyExecutor


class SQLAgentNodes:
    """Node implementations, bound to one run's dependencies."""

    def __init__(self, dependencies: AgentDependencies) -> None:
        self._provider = dependencies.provider
        self._guard = dependencies.guard
        self._executor = dependencies.executor

    # -- 1. intent ----------------------------------------------------------
    async def classify_intent(self, state: AgentState) -> AgentUpdate:
        """Ask the model whether the question is answerable with SQL."""
        started = time.perf_counter()
        question = state["question"]
        response = await self._provider.generate(
            LLMRequest(
                messages=[
                    LLMMessage("system", system_prompt()),
                    LLMMessage("user", classify_prompt(question)),
                ],
                response_format="json",
                max_output_tokens=256,
                metadata={"step": NODE_CLASSIFY},
            )
        )
        payload = parse_json_object(response.text)
        intent = str(payload.get("intent", "")).strip().lower()
        if intent not in VALID_INTENTS:
            intent = INTENT_DATA if payload.get("requires_sql") is True else INTENT_OUT_OF_SCOPE
        reason = str(payload.get("reason") or "").strip()[:500]

        update: AgentUpdate = {
            "intent": intent,
            "intent_reason": reason,
            "attempts": 0,
            "validation_status": "not_run",
            "validation_issues": [],
            "trace": [_step(NODE_CLASSIFY, started, detail=intent)],
        }
        if intent == INTENT_SCHEMA:
            update["explanation"] = (
                "The SQL agent works on NovaMart business data: customers, products, "
                "orders, order items and support tickets. Ask for a metric, ranking or "
                "trend and it will write a read-only query."
            )
        elif intent == INTENT_OUT_OF_SCOPE:
            update["explanation"] = reason or (
                "That question is outside the read-only NovaMart analytics scope, so no "
                "SQL was generated."
            )
        return update

    # -- 2. schema ----------------------------------------------------------
    async def retrieve_schema(self, state: AgentState) -> AgentUpdate:
        """Select approved tables deterministically and render prompt context."""
        started = time.perf_counter()
        tables = select_relevant_tables(state["question"])
        context = render_schema_context(tables)
        return {
            "schema_tables": tables,
            "schema_context": context,
            "trace": [_step(NODE_SCHEMA, started, detail=", ".join(tables))],
        }

    # -- 3. generation ------------------------------------------------------
    async def generate_sql(self, state: AgentState) -> AgentUpdate:
        """Ask the model for one SELECT statement, repairing on retry."""
        started = time.perf_counter()
        attempt = int(state.get("attempts", 0)) + 1
        issues = state.get("validation_issues") or []
        previous_sql = state.get("sql") if issues else None
        rejection = "; ".join(issue.get("message", "") for issue in issues) if issues else None

        response = await self._provider.generate(
            LLMRequest(
                messages=[
                    LLMMessage("system", system_prompt()),
                    LLMMessage(
                        "user",
                        generate_prompt(
                            state["question"],
                            schema_context=state.get("schema_context", ""),
                            previous_sql=previous_sql,
                            rejection=rejection,
                        ),
                    ),
                ],
                response_format="json",
                max_output_tokens=1024,
                metadata={"step": NODE_GENERATE, "attempt": str(attempt)},
            )
        )
        sql = _sql_from_reply(response.text)
        return {
            "sql": sql.strip(),
            "attempts": attempt,
            "trace": [
                _step(
                    NODE_GENERATE,
                    started,
                    detail=f"attempt {attempt}" + (" (repair)" if issues else ""),
                )
            ],
        }

    # -- 4. validation ------------------------------------------------------
    async def validate_sql(self, state: AgentState) -> AgentUpdate:
        """Run the AST guard. Only a valid statement reaches execution."""
        started = time.perf_counter()
        result = self._guard.validate(state.get("sql", ""))
        if result.is_valid and result.query is not None:
            return {
                "sql": result.query.sql,
                "validated_query": result.query,
                "validation_status": "valid",
                "validation_issues": [],
                "trace": [
                    _step(
                        NODE_VALIDATE,
                        started,
                        detail=(
                            f"{result.query.statement_type} on "
                            f"{', '.join(result.query.tables) or 'no tables'}"
                        ),
                    )
                ],
            }

        issues = [{"code": issue.code, "message": issue.message} for issue in result.issues]
        return {
            "validated_query": None,
            "validation_status": "rejected",
            "validation_issues": issues,
            "trace": [
                _step(
                    NODE_VALIDATE,
                    started,
                    status="failed",
                    detail=issues[0]["message"] if issues else "rejected",
                )
            ],
        }

    # -- 5. execution -------------------------------------------------------
    async def execute_sql(self, state: AgentState) -> AgentUpdate:
        """Execute the validated statement on the read-only connection."""
        started = time.perf_counter()
        query = state.get("validated_query")
        if query is None:  # pragma: no cover - guarded by the routing edge
            raise LLMProviderError("Internal error: execution reached without a validated query.")

        outcome = await self._executor.execute(query)
        rows = [list(row) for row in outcome.rows]
        return {
            "columns": list(outcome.columns),
            "rows": rows,
            "row_count": outcome.row_count,
            "truncated": outcome.truncated,
            "execution_duration_ms": outcome.duration_ms,
            "trace": [
                _step(
                    NODE_EXECUTE,
                    started,
                    detail=(
                        f"{outcome.row_count} rows in {outcome.duration_ms:.0f} ms"
                        + (" (truncated)" if outcome.truncated else "")
                    ),
                )
            ],
        }

    # -- 6. summarization ---------------------------------------------------
    async def summarize_results(self, state: AgentState) -> AgentUpdate:
        """Turn the result set into one business explanation plus a chart hint."""
        started = time.perf_counter()
        response = await self._provider.generate(
            LLMRequest(
                messages=[
                    LLMMessage("system", system_prompt()),
                    LLMMessage(
                        "user",
                        summarize_prompt(
                            state["question"],
                            sql=state.get("sql", ""),
                            columns=state.get("columns", []),
                            rows=state.get("rows", []),
                            row_count=int(state.get("row_count", 0)),
                            truncated=bool(state.get("truncated", False)),
                            currency="USD",
                        ),
                    ),
                ],
                response_format="json",
                max_output_tokens=512,
                metadata={"step": NODE_SUMMARIZE},
            )
        )
        payload = parse_json_object(response.text)
        answer = str(payload.get("answer") or "").strip()[:1000]
        chart_type = str(payload.get("chart_type") or "table").strip().lower()
        if chart_type not in VALID_CHART_TYPES:
            chart_type = "table"
        if not answer:
            answer = (
                f"The query returned {state.get('row_count', 0)} rows. "
                "No explanation could be generated from the result."
            )
        return {
            "explanation": answer,
            "chart_type": chart_type,
            "trace": [_step(NODE_SUMMARIZE, started, detail=chart_type)],
        }


def _step(
    node: str, started: float, *, status: str = "completed", detail: str | None = None
) -> AgentStep:
    return AgentStep(
        node=node,
        status=status,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        detail=detail,
    )


def _sql_from_reply(text: str) -> str:
    """Extract the statement from a generation reply.

    The prompt asks for JSON, and that is preferred. Models still occasionally
    answer with the bare statement, so a reply that is not JSON is treated as
    SQL text and handed to the guard, which validates it either way. Nothing is
    executed on trust here.
    """
    try:
        payload = parse_json_object(text)
    except LLMProviderError:
        statement = text.strip()
        if statement.startswith("```"):
            statement = statement.strip("`").strip()
            if statement.lower().startswith("sql"):
                statement = statement[3:]
        return statement.strip()
    candidate = payload.get("sql")
    return candidate.strip() if isinstance(candidate, str) else ""


__all__ = [
    "AgentDependencies",
    "SQLAgentNodes",
    "parse_json_object",
]
