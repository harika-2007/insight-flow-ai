"""Application service that runs the SQL agent and shapes its answer.

The graph owns the workflow; this service owns the transaction boundary and the
HTTP-facing contract: it derives the final status, records every run in the
history table (including refusals), and turns workflow state into an
``AskResponse``. No SQL is executed here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from app.ai.agent.graph import build_sql_graph
from app.ai.agent.nodes import AgentDependencies, SQLAgentNodes
from app.ai.agent.state import AgentState
from app.ai.provider import LLMProvider
from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.repositories.sql_history import SqlHistoryRepository
from app.schemas.sql import (
    AgentStepPayload,
    AskResponse,
    ChartHint,
    Intent,
    QueryResult,
    QueryStatus,
    SQLValidation,
    ValidationIssue,
    ValidationStatus,
)
from app.sql_guard.executor import JsonValue, ReadOnlyExecutor
from app.sql_guard.validator import SQLGuard

logger = get_logger(__name__)

_NUMERIC_TEXT = re.compile(r"^-?\d+(?:\.\d+)?$")
_CHART_TYPES = frozenset({"bar", "line", "pie", "table"})


@dataclass(frozen=True, slots=True)
class SqlAgentDependencies:
    """Everything one ask request needs."""

    settings: Settings
    provider: LLMProvider
    guard: SQLGuard
    executor: ReadOnlyExecutor
    history: SqlHistoryRepository


class SqlAgentService:
    """Coordinate one natural-language question from prompt to stored answer."""

    def __init__(self, dependencies: SqlAgentDependencies) -> None:
        self._settings = dependencies.settings
        self._provider = dependencies.provider
        self._guard = dependencies.guard
        self._executor = dependencies.executor
        self._history = dependencies.history

    async def ask(self, question: str) -> AskResponse:
        """Run the workflow once and persist the outcome."""
        created_at = datetime.now(tz=UTC)
        nodes = SQLAgentNodes(
            AgentDependencies(
                provider=self._provider, guard=self._guard, executor=self._executor
            )
        )
        graph = build_sql_graph(nodes)

        try:
            state = cast(
                AgentState,
                await graph.ainvoke({"question": question, "trace": []}),
            )
        except AppError as exc:
            # A refused or failed run is still part of the audit trail.
            await self._history.record(
                question=question,
                status=QueryStatus.failed.value,
                intent="data_question",
                sql=None,
                row_count=0,
                duration_ms=None,
                explanation=exc.message,
                chart_type=None,
                error_code=exc.code,
            )
            raise

        response = self._build_response(question, state, created_at)
        await self._history.record(
            question=question,
            status=response.status.value,
            intent=response.intent.value,
            sql=response.sql,
            row_count=response.result.row_count if response.result else 0,
            duration_ms=response.execution_duration_ms,
            explanation=response.explanation,
            chart_type=response.chart.type,
            error_code=(
                response.validation.issues[0].code
                if response.validation.status is ValidationStatus.rejected
                and response.validation.issues
                else None
            ),
        )
        logger.info(
            "sql agent run finished",
            extra={
                "intent": response.intent.value,
                "status": response.status.value,
                "validation": response.validation.status.value,
                "row_count": response.result.row_count if response.result else 0,
                "execution_duration_ms": response.execution_duration_ms,
            },
        )
        return response

    # -- response shaping ---------------------------------------------------
    def _build_response(
        self, question: str, state: AgentState, created_at: datetime
    ) -> AskResponse:
        intent = _as_intent(state.get("intent"))
        validation_status = _as_validation_status(state.get("validation_status"))
        query = state.get("validated_query")
        issues = [
            ValidationIssue(
                code=str(issue.get("code", "rejected")),
                message=str(issue.get("message", "")),
            )
            for issue in state.get("validation_issues") or []
        ]

        result: QueryResult | None = None
        if query is not None and validation_status is ValidationStatus.valid:
            columns = list(state.get("columns") or [])
            rows: list[list[JsonValue]] = [list(row) for row in state.get("rows") or []]
            result = QueryResult(
                columns=columns,
                rows=rows,
                row_count=int(state.get("row_count", len(rows))),
                truncated=bool(state.get("truncated", False)),
            )

        if intent is not Intent.data_question:
            status = QueryStatus.out_of_scope
        elif validation_status is ValidationStatus.rejected:
            status = QueryStatus.rejected
        else:
            status = QueryStatus.succeeded

        explanation = str(state.get("explanation") or "").strip()
        if not explanation:
            if status is QueryStatus.rejected and issues:
                explanation = (
                    "The generated query was refused by the SQL guard: "
                    f"{issues[0].message}"
                )
            elif status is QueryStatus.succeeded:
                explanation = (
                    f"The query returned {result.row_count if result else 0} rows."
                )
            else:
                explanation = "The question could not be answered from the approved data."

        return AskResponse(
            question=question,
            intent=intent,
            status=status,
            sql=str(state.get("sql") or "") or None,
            validation=SQLValidation(
                status=validation_status,
                statement_type=query.statement_type if query else None,
                tables=list(query.tables) if query else [],
                issues=issues,
            ),
            result=result,
            execution_duration_ms=round(float(state.get("execution_duration_ms") or 0.0), 2),
            explanation=explanation,
            chart=build_chart_hint(
                str(state.get("chart_type") or "table"),
                result.columns if result else [],
                result.rows if result else [],
            ),
            trace=_as_trace(state.get("trace")),
            created_at=created_at,
        )


def build_chart_hint(
    requested: str, columns: list[str], rows: list[list[JsonValue]]
) -> ChartHint:
    """Turn a model suggestion into a chart only where the data supports it.

    The model picks the intent (bar, line, pie); the axes are derived from the
    actual result set, so the suggestion can never point at a column that does
    not exist or render an empty chart.
    """
    kind = requested if requested in _CHART_TYPES else "table"
    if kind == "table" or not columns or not rows:
        return ChartHint(type="table")

    numeric_columns = [
        name
        for index, name in enumerate(columns)
        if any(_is_numeric_like(row[index]) for row in rows if index < len(row))
    ]
    if not numeric_columns:
        return ChartHint(type="table")

    label_columns = [name for name in columns if name not in numeric_columns]
    x_axis = label_columns[0] if label_columns else columns[0]
    y_axis = [name for name in numeric_columns if name != x_axis][:3]
    if not y_axis:
        return ChartHint(type="table")

    if kind == "pie":
        if not label_columns:
            return ChartHint(type="table")
        y_axis = y_axis[:1]
    return ChartHint(type=kind, x_axis=x_axis, y_axis=y_axis)


def _is_numeric_like(value: JsonValue) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and bool(_NUMERIC_TEXT.match(value))


def _as_intent(value: Any) -> Intent:
    try:
        return Intent(str(value))
    except ValueError:
        return Intent.out_of_scope


def _as_validation_status(value: Any) -> ValidationStatus:
    try:
        return ValidationStatus(str(value))
    except ValueError:
        return ValidationStatus.not_run


def _as_trace(value: Any) -> list[AgentStepPayload]:
    steps: list[AgentStepPayload] = []
    for raw in value or []:
        if not isinstance(raw, dict):
            continue
        status = raw.get("status")
        steps.append(
            AgentStepPayload(
                node=str(raw.get("node", "unknown")),
                status="failed" if status == "failed" else "completed",
                duration_ms=max(0.0, float(raw.get("duration_ms") or 0.0)),
                detail=str(raw["detail"]) if raw.get("detail") else None,
            )
        )
    return steps
