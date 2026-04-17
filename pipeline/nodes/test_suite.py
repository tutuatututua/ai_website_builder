"""Step 7 – Test Suite.

Hardcoded (deterministic) validation scripts — NO LLM calls.
Checks structural consistency of the generated design and code, then
produces fix_instructions for the fix-loop when issues are found.
"""
from __future__ import annotations

import re

import structlog

from pipeline.nodes.ux_ui_designer import normalize_pages
from pipeline.state import DesignState

logger = structlog.get_logger()


# ── individual checks ───────────────────────────────────────────────────

def _check_duplicate_routes(frontend: dict) -> list[dict]:
    """No duplicate page files in frontend pages."""
    errors = []
    files: dict[str, str] = {}
    for page in frontend.get("pages", []):
        file = page.get("file", "")
        if file in files:
            errors.append({
                "check": "duplicate_route",
                "severity": "high",
                "message": f"Duplicate file '{file}' used by both '{files[file]}' and '{page.get('name')}'",
                "affected_files": [],
            })
        else:
            files[file] = page.get("name", "?")
    return errors


def _check_api_coverage(frontend: dict, backend: dict) -> list[dict]:
    """Every frontend API dependency must have a matching backend endpoint."""
    errors = []
    backend_paths: set[str] = set()
    for module in backend.get("modules", []):
        for ep in module.get("endpoints", []):
            backend_paths.add(f"{ep.get('method', '').upper()} {ep.get('path', '')}")

    for page in frontend.get("pages", []):
        for dep in page.get("api_dependencies", []):
            key = f"{dep.get('method', '').upper()} {dep.get('endpoint', '')}"
            if key not in backend_paths:
                errors.append({
                    "check": "missing_api_endpoint",
                    "severity": "high",
                    "message": f"Page '{page.get('name')}' depends on {key} but no backend endpoint exists",
                    "affected_files": [],
                })
    return errors


def _check_entity_tables(knowledge_graph: dict, database: dict) -> list[dict]:
    """Every knowledge-graph entity should have a database table."""
    errors = []
    table_names = {
        t.get("name", "").lower()
        for t in database.get("tables", [])
    }
    for entity in knowledge_graph.get("entities", []):
        name = entity.get("name", "")
        # Allow plural or singular match
        candidates = {name.lower(), name.lower() + "s", name.lower() + "es"}
        if not candidates & table_names:
            errors.append({
                "check": "missing_table",
                "severity": "high",
                "message": f"Entity '{name}' has no matching database table",
                "affected_files": [],
            })
    return errors


def _check_journey_pages(user_journey: dict, frontend: dict) -> list[dict]:
    """Every page referenced in journeys should exist in frontend."""
    errors = []
    page_names = {
        p.get("name", "").lower()
        for p in frontend.get("pages", [])
    }
    for journey in user_journey.get("journeys", []):
        for step in journey.get("steps", []):
            page = step.get("page", "")
            if page and page.lower() not in page_names:
                errors.append({
                    "check": "journey_missing_page",
                    "severity": "medium",
                    "message": f"Journey '{journey.get('name')}' step {step.get('step_number')} references page '{page}' which does not exist",
                    "affected_files": [],
                })
    return errors


def _check_project_structure_duplicates(project_structure: list) -> list[dict]:
    """File tree must have no duplicate paths."""
    errors = []
    seen: set[str] = set()
    for f in project_structure:
        path = f.get("path", "")
        if path in seen:
            errors.append({
                "check": "duplicate_file_path",
                "severity": "high",
                "message": f"Duplicate file path in project structure: '{path}'",
                "affected_files": [path],
            })
        seen.add(path)
    return errors


def _check_generated_files(generated_files: list, project_structure: list) -> list[dict]:
    """Generated file content must not be empty; path must match project_structure.

    Only validates frontend files — backend/API/database are context only.
    """
    errors = []
    # Only check frontend files since backend/database are not code-generated
    frontend_paths = {
        f.get("path", "") for f in project_structure
        if f.get("path", "").replace("\\", "/").startswith("frontend/")
    }

    for gf in generated_files:
        path = gf.get("path", "")
        content = gf.get("content", "")

        if not content or not content.strip():
            errors.append({
                "check": "empty_file_content",
                "severity": "high",
                "message": f"Generated file '{path}' has empty content",
                "affected_files": [path],
            })

        if path and path not in frontend_paths:
            errors.append({
                "check": "unexpected_file",
                "severity": "medium",
                "message": f"Generated file '{path}' not in project_structure",
                "affected_files": [path],
            })
    return errors


def _check_backend_conflicting_paths(backend: dict) -> list[dict]:
    """No conflicting API paths in backend."""
    errors = []
    seen: dict[str, str] = {}
    for module in backend.get("modules", []):
        for ep in module.get("endpoints", []):
            key = f"{ep.get('method', '').upper()} {ep.get('path', '')}"
            if key in seen:
                errors.append({
                    "check": "conflicting_api_path",
                    "severity": "high",
                    "message": f"Conflicting API path {key} in modules '{seen[key]}' and '{module.get('name')}'",
                    "affected_files": [],
                })
            else:
                seen[key] = module.get("name", "?")
    return errors


def _check_theme_hex_colors(theme: dict) -> list[dict]:
    """Theme colors must be valid hex."""
    errors = []
    palette = theme.get("color_palette", {})
    hex_re = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
    for key, val in palette.items():
        if isinstance(val, str) and not hex_re.match(val):
            errors.append({
                "check": "invalid_hex_color",
                "severity": "medium",
                "message": f"Theme color_palette.{key} = '{val}' is not a valid hex color",
                "affected_files": [],
            })
    return errors


# ── build fix instructions from errors ──────────────────────────────────

def _errors_to_fix_instructions(errors: list[dict]) -> list[dict]:
    """Convert check errors into fix_instructions for the fix loop."""
    instructions = []
    for err in errors:
        instructions.append({
            "priority": err.get("severity", "medium"),
            "affected_files": err.get("affected_files", []),
            "suggested_fix": err["message"],
        })
    return instructions


# ── main node ───────────────────────────────────────────────────────────

async def test_suite(state: DesignState) -> dict:
    """Run hardcoded validation checks — zero LLM calls.

    Returns phase1 results and, if issues found, fix_instructions for the
    fix loop.
    """
    frontend = state.get("frontend", {})
    backend = state.get("backend", {})
    database = state.get("database", {})
    knowledge_graph = state.get("knowledge_graph", {})
    user_journey = state.get("user_journey", {})
    theme = state.get("theme", {})
    project_structure = state.get("project_structure", [])
    generated_files = state.get("generated_files", [])

    # Deterministically fix duplicate/invalid page filenames before any check
    if frontend.get("pages"):
        frontend = {**frontend, "pages": normalize_pages(frontend["pages"])}

    # Run all checks
    all_errors: list[dict] = []
    all_errors.extend(_check_duplicate_routes(frontend))
    all_errors.extend(_check_api_coverage(frontend, backend))
    all_errors.extend(_check_entity_tables(knowledge_graph, database))
    all_errors.extend(_check_journey_pages(user_journey, frontend))
    all_errors.extend(_check_project_structure_duplicates(project_structure))
    all_errors.extend(_check_generated_files(generated_files, project_structure))
    all_errors.extend(_check_backend_conflicting_paths(backend))
    all_errors.extend(_check_theme_hex_colors(theme))

    phase1_results = {check["check"]: check for check in all_errors}
    phase1_pass = len(all_errors) == 0
    overall_verdict = "pass" if phase1_pass else "fail"

    logger.info(
        "test_suite_done",
        total_checks=8,
        errors_found=len(all_errors),
        verdict=overall_verdict,
    )

    result: dict = {
        "frontend": frontend,   # return normalized frontend so state is updated
        "test_results": {
            "phase1_results": phase1_results,
            "phase1_pass": phase1_pass,
            "overall_verdict": overall_verdict,
        },
    }

    existing = state.get("existing_design")
    version = (existing.get("version", 0) + 1) if existing else 1

    # Always assemble design_output so the UI can show results even with errors.
    # Mark partial=True when there are unresolved issues so the frontend can warn the user.
    result["design_output"] = {
        "version": version,
        "change_type": state.get("change_type", "new_project"),
        "partial": len(all_errors) > 0,
        "theme": theme,
        "user_journey": user_journey,
        "knowledge_graph": knowledge_graph,
        "frontend": frontend,
        "backend": backend,
        "database": database,
        "project_structure": project_structure,
        "generated_files": generated_files,
        "tests": state.get("test_results", {}),
    }

    if all_errors:
        result["validation_errors"] = [e["message"] for e in all_errors]
        result["fix_instructions"] = _errors_to_fix_instructions(all_errors)
    else:
        result["validation_errors"] = []
        result["fix_instructions"] = []

    return result
