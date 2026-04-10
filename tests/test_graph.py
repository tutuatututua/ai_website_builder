"""Tests for the LangGraph pipeline structure and wiring."""

from pipeline.graph import _route_after_analysis, _should_fix_or_end, build_graph


class TestGraphStructure:
    def test_graph_has_all_8_nodes(self):
        g = build_graph()
        expected_nodes = {
            "requirement_analyzer",
            "change_analyzer",
            "context_builder",
            "ux_ui_designer",
            "system_architect",
            "code_generator",
            "test_suite",
            "fix_loop",
        }
        assert set(g.nodes.keys()) == expected_nodes

    def test_graph_node_count(self):
        g = build_graph()
        assert len(g.nodes) == 8


class TestFixLoopRouting:
    def test_routes_to_fix_when_errors_exist(self):
        state = {"validation_errors": ["error1"], "fix_attempts": 0}
        assert _should_fix_or_end(state) == "fix_loop"

    def test_routes_to_fix_on_second_attempt(self):
        state = {"validation_errors": ["error1"], "fix_attempts": 2}
        assert _should_fix_or_end(state) == "fix_loop"

    def test_routes_to_end_when_max_attempts_reached(self):
        state = {"validation_errors": ["error1"], "fix_attempts": 3}
        assert _should_fix_or_end(state) == "end"

    def test_routes_to_end_when_no_errors(self):
        state = {"validation_errors": [], "fix_attempts": 0}
        assert _should_fix_or_end(state) == "end"

    def test_routes_to_end_when_errors_missing(self):
        state = {}
        assert _should_fix_or_end(state) == "end"


class TestAnalysisRouting:
    def test_routes_to_end_when_clarification_is_needed(self):
        state = {"clarification_needed": True}
        assert _route_after_analysis(state) == "end"

    def test_routes_fresh_builds_to_context_builder(self):
        state = {"clarification_needed": False, "existing_design": None}
        assert _route_after_analysis(state) == "context_builder"

    def test_routes_incremental_builds_to_change_analyzer(self):
        state = {"clarification_needed": False, "existing_design": {"version": 1}}
        assert _route_after_analysis(state) == "change_analyzer"
