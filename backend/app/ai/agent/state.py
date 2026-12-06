"""State carried between LangGraph nodes in the SQL agent."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from app.sql_guard.executor import JsonValue
from app.sql_guard.validator import ValidatedQuery


class AgentStep(TypedDict):
    """One executed node, recorded for the UI's processing trace."""

    node: str
    status: str
    duration_ms: float
    detail: str | None


class AgentState(TypedDict, total=False):
    """Everything the workflow knows about one question.

    Keys are written as the graph advances. ``trace`` is additive so every node
    appends its own step instead of overwriting the ones before it.
    """

    question: str
    intent: str
    intent_reason: str

    schema_tables: list[str]
    schema_context: str

    sql: str
    attempts: int
    validation_status: str
    validation_issues: list[dict[str, str]]
    validated_query: ValidatedQuery | None

    columns: list[str]
    rows: list[list[JsonValue]]
    row_count: int
    truncated: bool
    execution_duration_ms: float | None

    explanation: str
    chart_type: str

    trace: Annotated[list[AgentStep], operator.add]


#: A node returns only the keys it changes; LangGraph merges them into state.
AgentUpdate = dict[str, Any]
