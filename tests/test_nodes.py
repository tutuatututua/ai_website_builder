"""Tests for individual pipeline nodes (mocked LLM)."""

import json
from unittest.mock import AsyncMock, patch

import pytest

from pipeline.nodes.requirement_analyzer import requirement_analyzer
from pipeline.nodes.change_analyzer import change_analyzer
from pipeline.nodes.test_suite import test_suite as run_test_suite


MOCK_REQUIREMENTS = {
    "project_name": "TestApp",
    "description": "A test application",
    "target_users": "developers and admins",
    "features": ["auth", "dashboard"],
    "pages": ["Home", "Dashboard"],
    "user_roles": ["admin", "user"],
    "data_entities": ["User", "Session"],
    "business_rules": [],
    "integrations": [],
    "non_functional": {"performance": "fast", "security": "jwt", "scalability": "horizontal"},
}


@pytest.fixture
def new_project_state():
    return {
        "user_input": "Build a dashboard app with user authentication and admin panel",
        "existing_design": None,
        "change_type": "",
        "requirements": {},
        "impact_analysis": {},
        "theme": {},
        "user_journey": {},
        "knowledge_graph": {},
        "frontend": {},
        "backend": {},
        "database": {},
        "project_structure": [],
        "generated_files": [],
        "test_results": {},
        "fix_instructions": [],
        "design_output": {},
        "validation_errors": [],
        "fix_attempts": 0,
    }


@pytest.mark.asyncio
async def test_requirement_analyzer(new_project_state):
    with patch("pipeline.nodes.requirement_analyzer.invoke_llm", new_callable=AsyncMock) as mock:
        # First call: intent check returns sufficient
        # Second call: requirement extraction returns mock requirements
        mock.side_effect = [
            {"sufficient": True, "confidence": "high", "missing": [], "questions": []},
            MOCK_REQUIREMENTS,
        ]
        result = await requirement_analyzer(new_project_state)

    assert "requirements" in result
    assert result["requirements"]["project_name"] == "TestApp"
    assert "features" in result["requirements"]
    assert mock.await_count == 2


@pytest.mark.asyncio
async def test_requirement_analyzer_allows_missing_pages_for_fresh_build(new_project_state):
    requirements_without_pages = dict(MOCK_REQUIREMENTS)
    requirements_without_pages["pages"] = []

    with patch("pipeline.nodes.requirement_analyzer.invoke_llm", new_callable=AsyncMock) as mock:
        mock.side_effect = [
            {"sufficient": True, "confidence": "high", "missing": [], "questions": []},
            requirements_without_pages,
        ]
        result = await requirement_analyzer(new_project_state)

    assert result["clarification_needed"] is False
    assert result["requirements"]["pages"] == []
    assert mock.await_count == 2


@pytest.mark.asyncio
async def test_requirement_analyzer_generates_project_name_when_missing(new_project_state):
    requirements_without_name = dict(MOCK_REQUIREMENTS)
    requirements_without_name["project_name"] = None

    with patch("pipeline.nodes.requirement_analyzer.invoke_llm", new_callable=AsyncMock) as mock:
        mock.side_effect = [
            {"sufficient": True, "confidence": "high", "missing": [], "questions": []},
            requirements_without_name,
        ]
        result = await requirement_analyzer(new_project_state)

    assert result["clarification_needed"] is False
    assert result["requirements"]["project_name"]
    assert result["requirements"]["project_name"] != "TestApp"
    assert mock.await_count == 2


@pytest.mark.asyncio
async def test_change_analyzer_fresh_build(new_project_state):
    """Fresh build should return defaults without calling the LLM."""
    new_project_state["requirements"] = MOCK_REQUIREMENTS

    result = await change_analyzer(new_project_state)

    assert result["change_type"] == "new_project"
    assert result["impact_analysis"]["theme_update_needed"] is True
    assert result["impact_analysis"]["journey_update_needed"] is True
    assert result["impact_analysis"]["graph_update_needed"] is True


@pytest.mark.asyncio
async def test_change_analyzer_incremental():
    state = {
        "user_input": "Add wishlist page",
        "existing_design": {"version": 1, "theme": {}, "frontend": {"pages": []}},
        "requirements": {"_target": "Wishlist", "pages": ["Wishlist"]},
    }

    mock_result = {
        "change_type": "add_page",
        "changes": [{"change_type": "add_page", "target": "Wishlist", "rationale": "User requested"}],
        "impact": {
            "affected_pages": ["Wishlist"],
            "affected_entities": ["Product"],
            "affected_apis": ["/api/wishlist"],
            "affected_journeys": ["BrowseAndSave"],
            "theme_update_needed": False,
            "journey_update_needed": True,
            "graph_update_needed": True,
        },
    }

    with patch("pipeline.nodes.change_analyzer.invoke_llm", new_callable=AsyncMock) as mock:
        mock.return_value = mock_result
        result = await change_analyzer(state)

    assert result["change_type"] == "add_page"
    assert result["impact_analysis"]["theme_update_needed"] is False
    assert "Wishlist" in result["impact_analysis"]["affected_pages"]


@pytest.mark.asyncio
async def test_test_suite_pass(new_project_state):
    """Test suite should pass when design is consistent."""
    new_project_state["frontend"] = {
        "pages": [
            {"name": "Home", "file": "Home.html", "api_dependencies": []},
            {"name": "Dashboard", "file": "Dashboard.html", "api_dependencies": []},
        ]
    }
    new_project_state["backend"] = {"modules": []}
    new_project_state["database"] = {"tables": []}
    new_project_state["knowledge_graph"] = {"entities": []}
    new_project_state["user_journey"] = {"journeys": []}
    new_project_state["theme"] = {"color_palette": {"primary": "#000000"}}

    result = await run_test_suite(new_project_state)

    assert result["validation_errors"] == []
    assert "design_output" in result


@pytest.mark.asyncio
async def test_test_suite_catches_duplicate_routes(new_project_state):
    """Test suite should detect duplicate routes."""
    new_project_state["frontend"] = {
        "pages": [
            {"name": "Home", "file": "Home.html", "api_dependencies": []},
            {"name": "Landing", "file": "Home.html", "api_dependencies": []},
        ]
    }
    new_project_state["backend"] = {"modules": []}
    new_project_state["database"] = {"tables": []}
    new_project_state["knowledge_graph"] = {"entities": []}
    new_project_state["user_journey"] = {"journeys": []}
    new_project_state["theme"] = {}

    result = await run_test_suite(new_project_state)

    assert len(result["validation_errors"]) > 0
    assert any("Duplicate file" in e for e in result["validation_errors"])
