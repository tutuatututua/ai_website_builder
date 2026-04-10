"""Step 8 – Fix Loop.

Uses a single LLM call to fix validation errors identified by the
hardcoded test suite.  Feeds fix_instructions for targeted repairs.
"""
from __future__ import annotations

import structlog

from pipeline.llm import invoke_llm, _json_dump
from pipeline.state import DesignState

FIX_LOOP_PROMPT = """\
Fix the following validation errors in the design and generated code.

FIX INSTRUCTIONS (ordered by priority):
{fix_instructions}

VALIDATION ERRORS:
{validation_errors}

CURRENT DESIGN:
    theme: {theme}
    knowledge_graph: {knowledge_graph}
    frontend: {frontend}
    backend: {backend}
    database: {database}
    project_structure: {project_structure}

GENERATED FILES (only those affected — fix content as needed):
{affected_files_content}

Return JSON with the corrected sections.  Include ONLY keys that changed:
{{
    "theme": {{ ... }},
    "knowledge_graph": {{ ... }},
    "frontend": {{ ... }},
    "backend": {{ ... }},
    "database": {{ ... }},
    "project_structure": [ ... ],
    "generated_files": [ {{"path": "<path>", "language": "<lang>", "content": "<fixed code>"}} ],
    "fixes_applied": ["<description of fix>"]
}}
"""

logger = structlog.get_logger()


async def fix_loop(state: DesignState) -> dict:
    """Attempt to auto-fix validation errors in the design."""
    errors = state.get("validation_errors", [])
    instructions = state.get("fix_instructions", [])
    attempts = state.get("fix_attempts", 0)

    logger.info("fix_loop_attempt", attempt=attempts + 1, errors=len(errors))

    # Gather only affected generated files to keep context small
    affected_paths: set[str] = set()
    for instr in instructions:
        affected_paths.update(instr.get("affected_files", []))

    affected_files = [
        f for f in state.get("generated_files", [])
        if f.get("path") in affected_paths
    ] if affected_paths else []

    prompt = FIX_LOOP_PROMPT.format(
        fix_instructions=_json_dump(instructions),
        validation_errors=_json_dump(errors),
        theme=_json_dump(state.get("theme", {})),
        knowledge_graph=_json_dump(state.get("knowledge_graph", {})),
        frontend=_json_dump(state.get("frontend", {})),
        backend=_json_dump(state.get("backend", {})),
        database=_json_dump(state.get("database", {})),
        project_structure=_json_dump(state.get("project_structure", [])),
        affected_files_content=_json_dump(affected_files),
    )
    result = await invoke_llm(prompt, "fix_loop")

    updates: dict = {"fix_attempts": attempts + 1, "validation_errors": []}

    # Merge only the sections the LLM chose to fix
    for key in ("theme", "knowledge_graph", "frontend", "backend", "database", "project_structure"):
        if key in result and result[key]:
            updates[key] = result[key]

    # Merge fixed generated files back (patch, not full replace)
    fixed_files = result.get("generated_files", [])
    if fixed_files:
        existing_files = list(state.get("generated_files", []))
        fixed_map = {f["path"]: f for f in fixed_files if "path" in f}
        updates["generated_files"] = [
            fixed_map.get(f.get("path"), f) for f in existing_files
        ]

    logger.info("fix_loop_applied", fixes=result.get("fixes_applied", []))
    return updates
