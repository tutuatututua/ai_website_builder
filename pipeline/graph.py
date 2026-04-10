"""LangGraph pipeline definition — 8-step optimised pipeline.

Steps:
  1. Routing          – requirement_analyzer (intent check + extraction)
  2. Change analyzer  – merged change_detector + impact_analyzer (1 LLM call)
  3. Context builder  – 4 parallel sub-tasks (knowledge graph, audience, theme, journeys)
  4. UX/UI designer   – page design
  5. System architect  – merged architecture + API + database (1 LLM call)
  6. Code generator   – parallel per file
  7. Test suite       – hardcoded validation scripts (0 LLM calls)
  8. Fix loop         – conditional, max 3 iterations
"""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.config import settings
from pipeline.nodes import (
    change_analyzer,
    code_generator,
    context_builder,
    fix_loop,
    requirement_analyzer,
    system_architect,
    test_suite,
    ux_ui_designer,
)
from pipeline.state import DesignState


# ── routing function for the fix-loop conditional edge ──────────────────

def _should_fix_or_end(state: DesignState) -> str:
    errors = state.get("validation_errors", [])
    attempts = state.get("fix_attempts", 0)
    if errors and attempts < settings.max_fix_attempts:
        return "fix_loop"
    return "end"


# ── routing after requirement_analyzer ──────────────────────────────────

def _route_after_analysis(state: DesignState) -> str:
    if state.get("clarification_needed"):
        return "end"              # pause pipeline — WS handler will ask user
    if state.get("existing_design"):
        return "change_analyzer"
    return "context_builder"


# ── graph builder ───────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    g = StateGraph(DesignState)

    # ── register nodes ──────────────────────────────────────────────────
    g.add_node("requirement_analyzer", requirement_analyzer)   # step 1
    g.add_node("change_analyzer", change_analyzer)             # step 2
    g.add_node("context_builder", context_builder)             # step 3
    g.add_node("ux_ui_designer", ux_ui_designer)               # step 4
    g.add_node("system_architect", system_architect)            # step 5
    g.add_node("code_generator", code_generator)               # step 6
    g.add_node("test_suite", test_suite)                       # step 7
    g.add_node("fix_loop", fix_loop)                           # step 8

    g.add_edge(START, "requirement_analyzer")

    g.add_conditional_edges(
        "requirement_analyzer",
        _route_after_analysis,
        {
            "change_analyzer": "change_analyzer",
            "context_builder": "context_builder",
            "end": END,
        },
    )
    g.add_edge("change_analyzer", "context_builder")
    g.add_edge("context_builder", "ux_ui_designer")
    g.add_edge("ux_ui_designer", "system_architect")
    g.add_edge("system_architect", "code_generator")
    g.add_edge("code_generator", "test_suite")
    g.add_conditional_edges(
        "test_suite",
        _should_fix_or_end,
        {"fix_loop": "fix_loop", "end": END},
    )
    g.add_edge("fix_loop", "test_suite")

    return g


def create_pipeline():
    """Compile the graph with an in-memory checkpointer and return the runnable."""
    graph = build_graph()
    memory = MemorySaver()
    return graph.compile(checkpointer=memory)
