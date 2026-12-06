"""Workflow tests for the SQL agent graph.

Every test drives the real compiled LangGraph workflow with a scripted provider
and a stub executor, so routing, repair and trace behaviour are verified without
a live model.
"""

from __future__ import annotations

import pytest

from app.ai.agent.graph import build_sql_graph
from app.ai.agent.nodes import (
    NODE_CLASSIFY,
    NODE_EXECUTE,
    NODE_GENERATE,
    NODE_SCHEMA,
    NODE_SUMMARIZE,
    NODE_VALIDATE,
    AgentDependencies,
    SQLAgentNodes,
)
from app.ai.agent.state import AgentState
from app.sql_guard.catalog import APPROVED_TABLE_NAMES
from app.sql_guard.validator import SQLGuard
from tests.fakes import DEFAULT_SQL, ScriptedProvider, StubExecutor

GUARD = SQLGuard(allowed_tables=APPROVED_TABLE_NAMES, default_row_limit=100, max_row_limit=200)
QUESTION = "How many orders do we have per status?"


def build(provider: ScriptedProvider, executor: StubExecutor | None = None):
    nodes = SQLAgentNodes(
        AgentDependencies(provider=provider, guard=GUARD, executor=executor or StubExecutor())
    )
    return build_sql_graph(nodes)


async def run(provider: ScriptedProvider, executor: StubExecutor | None = None) -> AgentState:
    graph = build(provider, executor)
    return await graph.ainvoke({"question": QUESTION, "trace": []})


def node_names(state: AgentState) -> list[str]:
    return [step["node"] for step in state["trace"]]


async def test_happy_path_runs_every_node_in_order() -> None:
    executor = StubExecutor()
    state = await run(ScriptedProvider(), executor)

    assert node_names(state) == [
        NODE_CLASSIFY,
        NODE_SCHEMA,
        NODE_GENERATE,
        NODE_VALIDATE,
        NODE_EXECUTE,
        NODE_SUMMARIZE,
    ]
    assert state["intent"] == "data_question"
    assert state["validation_status"] == "valid"
    assert state["row_count"] == 2
    assert state["columns"] == ["status", "orders"]
    assert state["explanation"]
    assert state["chart_type"] == "bar"
    # The executor only ever receives a validated, limit-injected statement.
    assert len(executor.queries) == 1
    assert executor.queries[0].sql.endswith("LIMIT 101")


async def test_schema_retrieval_picks_relevant_tables() -> None:
    state = await run(ScriptedProvider())
    assert "orders" in state["schema_tables"]
    assert "orders" in state["schema_context"]


async def test_out_of_scope_question_stops_before_sql_generation() -> None:
    provider = ScriptedProvider(
        {
            "classify_intent": [
                {
                    "intent": "out_of_scope",
                    "requires_sql": False,
                    "reason": "This is a weather question, not a NovaMart metric.",
                }
            ]
        }
    )
    state = await run(provider)

    assert node_names(state) == [NODE_CLASSIFY]
    assert state["intent"] == "out_of_scope"
    assert state["explanation"].startswith("This is a weather question")
    assert "sql" not in state
    assert provider.calls == ["classify_intent"]


async def test_destructive_sql_is_repaired_before_execution() -> None:
    provider = ScriptedProvider(
        {
            "generate_sql": [
                {"sql": "DROP TABLE orders", "reasoning": "wrong"},
                {"sql": DEFAULT_SQL, "reasoning": "fixed"},
            ]
        }
    )
    executor = StubExecutor()
    state = await run(provider, executor)

    assert state["attempts"] == 2
    assert state["validation_status"] == "valid"
    assert node_names(state).count(NODE_GENERATE) == 2
    assert provider.calls == [
        "classify_intent",
        "generate_sql",
        "generate_sql",
        "summarize_results",
    ]
    # The rejected statement never reached the executor.
    assert len(executor.queries) == 1
    assert executor.queries[0].sql.startswith("SELECT")


async def test_statement_that_stays_unsafe_is_never_executed() -> None:
    provider = ScriptedProvider(
        {"generate_sql": [{"sql": "DELETE FROM orders", "reasoning": "no"}]}
    )
    executor = StubExecutor()
    state = await run(provider, executor)

    assert state["validation_status"] == "rejected"
    assert state["attempts"] == 2
    assert NODE_EXECUTE not in node_names(state)
    assert executor.queries == []
    assert state["validation_issues"][0]["code"] == "forbidden_statement"


async def test_unauthorized_table_is_repaired() -> None:
    provider = ScriptedProvider(
        {
            "generate_sql": [
                {"sql": "SELECT * FROM payroll", "reasoning": "wrong table"},
                {"sql": "SELECT * FROM customers LIMIT 10", "reasoning": "approved table"},
            ]
        }
    )
    state = await run(provider)
    assert state["validation_status"] == "valid"
    assert state["validated_query"] is not None
    assert state["validated_query"].tables == ("customers",)


async def test_repair_prompt_carries_the_rejection_reason() -> None:
    provider = ScriptedProvider(
        {
            "generate_sql": [
                {"sql": "SELECT * FROM payroll"},
                {"sql": DEFAULT_SQL},
            ]
        }
    )
    await run(provider)
    repair_prompt = provider.requests[2].messages[-1].content
    assert "<rejection>" in repair_prompt
    assert "payroll" in repair_prompt


async def test_malformed_model_output_is_a_provider_error() -> None:
    """Classification must be structured; unparseable output is a 502, not a guess."""
    from app.core.errors import LLMProviderError

    provider = ScriptedProvider({"classify_intent": ["I think this is about orders."]})
    with pytest.raises(LLMProviderError):
        await run(provider)


async def test_bare_sql_reply_is_still_validated() -> None:
    """A model that answers with raw SQL gets validated, not trusted."""
    provider = ScriptedProvider({"generate_sql": ["SELECT count(*) AS orders FROM orders"]})
    state = await run(provider)
    assert state["validation_status"] == "valid"
    assert state["validated_query"] is not None
    assert state["validated_query"].sql.endswith("LIMIT 101")


async def test_bare_destructive_reply_is_rejected() -> None:
    provider = ScriptedProvider({"generate_sql": ["DROP TABLE orders"]})
    executor = StubExecutor()
    state = await run(provider, executor)
    assert state["validation_status"] == "rejected"
    assert executor.queries == []


async def test_trace_records_real_durations() -> None:
    state = await run(ScriptedProvider())
    assert all(step["duration_ms"] >= 0 for step in state["trace"])
    assert all(step["status"] == "completed" for step in state["trace"])
