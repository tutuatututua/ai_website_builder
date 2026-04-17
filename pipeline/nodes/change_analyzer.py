"""Step 2 – Change Analyzer.

Merges the old change_detector + impact_analyzer into a single LLM call
for incremental updates.  For fresh builds the node seeds defaults without
calling the LLM at all.
"""
from __future__ import annotations

from pipeline.llm import invoke_llm, _json_dump, _slim_existing_design
from pipeline.state import DesignState

CHANGE_ANALYZER_PROMPT = """\
You are analysing what changed between the user's new request and the
existing design.  Detect the changes AND assess their impact in a single
pass.

USER INPUT:
{user_input}

REQUIREMENTS (extracted):
{requirements}

EXISTING DESIGN:
{existing_design}

Return JSON:
{{
    "change_type": "<add_page|update_page|delete_page|add_feature|update_feature|update_theme>",
    "changes": [
        {{
            "change_type": "<type>",
            "target": "<page / feature / entity name>",
            "rationale": "<why this change is needed>"
        }}
    ],
    "impact": {{
        "affected_pages": ["<page>"],
        "affected_entities": ["<entity>"],
        "affected_apis": ["<api path>"],
        "affected_journeys": ["<journey name>"],
        "theme_update_needed": <true|false>,
        "journey_update_needed": <true|false>,
        "graph_update_needed": <true|false>
    }}
}}
"""


async def change_analyzer(state: DesignState) -> dict:
    """Detect changes and analyse impact.

    * Fresh build  → deterministic seed (no LLM).
    * Incremental   → single LLM call combining detection + impact.
    """
    existing = state.get("existing_design")

    # ── fresh build: no existing design to diff against ─────────────────
    if not existing:
        return {
            "change_type": "new_project",
            "changes": [],
            "impact_analysis": {
                "affected_pages": [],
                "affected_entities": [],
                "affected_apis": [],
                "affected_journeys": [],
                "theme_update_needed": True,
                "journey_update_needed": True,
                "graph_update_needed": True,
            },
        }

    # ── incremental update: one LLM call ────────────────────────────────
    prompt = CHANGE_ANALYZER_PROMPT.format(
        user_input=state["user_input"],
        requirements=_json_dump(state.get("requirements", {})),
        existing_design=_json_dump(_slim_existing_design(existing)),
    )
    result = await invoke_llm(prompt, "change_analyzer")

    return {
        "change_type": result.get("change_type", "update_page"),
        "changes": result.get("changes", []),
        "impact_analysis": result.get("impact", {}),
    }
