"""Step 3 – Context Builder.

Runs three parallel LLM sub-tasks: knowledge graph, theme, and user journeys.
"""
from __future__ import annotations

import asyncio

import structlog

from pipeline.llm import invoke_llm, _json_dump
from pipeline.state import DesignState

logger = structlog.get_logger()

# ── sub-task prompts ────────────────────────────────────────────────────

THEME_PROMPT = """\
Design or update the global theme for the web application.

REQUIREMENTS:
{requirements}

EXISTING THEME (update only changed fields):
{existing}

IMPACT ANALYSIS:
{impact}

Return JSON with keys:
- "style": e.g. "modern-minimal"
- "color_palette": {{"primary","secondary","accent","background","surface","text_primary","text_secondary","error","success","warning"}} (all hex)
- "typography": {{"font_family_heading","font_family_body","font_size_base","font_weight_heading","font_weight_body","line_height","scale_ratio"}}
- "layout_rules": {{"max_width","grid_columns","spacing_unit","breakpoints":{{"mobile","tablet","desktop","wide"}},"container_padding"}}
- "components": list of {{"name","variants","props","styles"}}
"""

USER_JOURNEYS_PROMPT = """\
Create or update user personas and journeys for the web application.

REQUIREMENTS:
{requirements}

EXISTING JOURNEYS (update only if needed):
{existing}

IMPACT ANALYSIS:
{impact}

CRITICAL — PAGE NAMING RULE:
The "page" field in every journey step MUST use the exact PascalCase page name that will be \
used as the HTML filename (without the .html extension). \
Use the same naming convention as frontend/pages/{{PageName}}.html. \
Examples: "Homepage", "ProductDetail", "Cart", "Checkout", "Payment", "OrderSuccess", \
"TrackOrder", "AdminDashboard", "AdminOrderDetail", "AdminInventory". \
Do NOT use human-readable descriptions like "Homepage / Product Catalog", \
"Shopping Cart", "Guest Checkout", "Order Confirmation", or "Admin Dashboard". \
If a step refers to a page outside the application (e.g. a bank app or email client), \
omit the "page" field entirely or set it to an empty string.

Return JSON with keys:
- "user_personas": list of {{"name","role","goals","pain_points"}}
- "journeys": list of {{"name","persona","goal","steps": [{{"step_number","page","action","expected_outcome","data_involved"}}]}}
"""

# Sub-task definitions: (state_key, impact_flag, prompt_template, label)
_SUBTASKS = [
    ("theme",           "theme_update_needed",    THEME_PROMPT,           "context_builder/theme"),
    ("user_journey",    "journey_update_needed",  USER_JOURNEYS_PROMPT,   "context_builder/user_journeys"),
]


# ── helpers ─────────────────────────────────────────────────────────────

async def _safe_invoke(prompt: str, label: str) -> dict:
    try:
        return await invoke_llm(prompt, label)
    except Exception:
        logger.error("context_builder_subtask_failed", subtask=label, exc_info=True)
        return {}


# ── main node ───────────────────────────────────────────────────────────

async def context_builder(state: DesignState) -> dict:
    """Run context sub-tasks in parallel and merge results."""
    impact = state.get("impact_analysis", {})
    existing = state.get("existing_design")
    reqs = _json_dump(state.get("requirements", {}))
    impact_str = _json_dump(impact)

    tasks: dict[str, asyncio.Task] = {}

    for state_key, flag, template, label in _SUBTASKS:
        if not existing or impact.get(flag, True):
            prompt = template.format(
                requirements=reqs,
                existing=_json_dump(existing.get(state_key, {})) if existing else "null",
                impact=impact_str,
            )
            tasks[state_key] = asyncio.create_task(_safe_invoke(prompt, label))

    results = {key: await task for key, task in tasks.items()}

    fallback = existing or {}
    return {
        key: results.get(key, fallback.get(key, {}))
        for key, *_ in _SUBTASKS
    }
