"""The compiled LangGraph workflow.

    START
      |
  classify_intent --(not a data question)--> END
      |
  retrieve_schema
      |
  generate_sql <--- (validation rejected, attempts left)
      |                        |
  validate_sql --(rejected, no attempts left)--> END
      |
  execute_sql
      |
  summarize_results
      |
     END

Every edge is explicit: there is no free-roaming agent loop, so a run always
terminates after at most two generations and one execution.
"""

from __future__ import annotations

from typing import Final

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.ai.agent.nodes import (
    INTENT_DATA,
    MAX_GENERATION_ATTEMPTS,
    NODE_CLASSIFY,
    NODE_EXECUTE,
    NODE_GENERATE,
    NODE_SCHEMA,
    NODE_SUMMARIZE,
    NODE_VALIDATE,
    SQLAgentNodes,
)
from app.ai.agent.state import AgentState

VALIDATED: Final = "valid"


def route_after_classification(state: AgentState) -> str:
    """Only a data question continues; the others end with an explanation."""
    return NODE_SCHEMA if state.get("intent") == INTENT_DATA else END


def route_after_validation(state: AgentState) -> str:
    """Execute a valid statement, or repair once, or stop."""
    if state.get("validation_status") == VALIDATED:
        return NODE_EXECUTE
    if int(state.get("attempts", 0)) < MAX_GENERATION_ATTEMPTS:
        return NODE_GENERATE
    return END


def build_sql_graph(nodes: SQLAgentNodes) -> CompiledStateGraph:
    """Wire and compile the workflow for one set of dependencies."""
    graph: StateGraph = StateGraph(AgentState)

    graph.add_node(NODE_CLASSIFY, nodes.classify_intent)
    graph.add_node(NODE_SCHEMA, nodes.retrieve_schema)
    graph.add_node(NODE_GENERATE, nodes.generate_sql)
    graph.add_node(NODE_VALIDATE, nodes.validate_sql)
    graph.add_node(NODE_EXECUTE, nodes.execute_sql)
    graph.add_node(NODE_SUMMARIZE, nodes.summarize_results)

    graph.add_edge(START, NODE_CLASSIFY)
    graph.add_conditional_edges(
        NODE_CLASSIFY,
        route_after_classification,
        {NODE_SCHEMA: NODE_SCHEMA, END: END},
    )
    graph.add_edge(NODE_SCHEMA, NODE_GENERATE)
    graph.add_edge(NODE_GENERATE, NODE_VALIDATE)
    graph.add_conditional_edges(
        NODE_VALIDATE,
        route_after_validation,
        {NODE_EXECUTE: NODE_EXECUTE, NODE_GENERATE: NODE_GENERATE, END: END},
    )
    graph.add_edge(NODE_EXECUTE, NODE_SUMMARIZE)
    graph.add_edge(NODE_SUMMARIZE, END)

    return graph.compile()
