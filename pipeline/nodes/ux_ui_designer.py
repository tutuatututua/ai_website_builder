from __future__ import annotations

from pipeline.llm import invoke_llm, _json_dump
from pipeline.state import DesignState

UX_UI_DESIGNER = """\
Design standalone HTML mockup pages for the web application.
Each page is a self-contained .html file that can be opened directly in a
browser.  All pages share a single theme CSS file at frontend/theme/theme.css
(linked via a relative path).  Pages link to each other with plain <a href>
tags following the user journey flow.

Each page lives at frontend/pages/{{PageName}}.html.

REQUIREMENTS:
{requirements}

THEME:
{theme}

USER JOURNEYS:
{user_journey}

KNOWLEDGE GRAPH:
{knowledge_graph}

CHANGES REQUESTED:
{changes}

Return JSON:
{{
    "pages": [
        {{
            "name": "<PageName>",
            "file": "<PageName>.html",
            "description": "<purpose>",
            "sections": [
                {{
                    "name": "<Section>",
                    "type": "<header|hero|nav|form|list|detail|footer|sidebar|modal|chart|cta>",
                    "description": "<what this section shows>",
                    "content_hints": ["<placeholder text / data descriptions>"]
                }}
            ],
            "navigation_links": [
                {{
                    "label": "<link text>",
                    "target_page": "<OtherPageName>.html",
                    "journey_ref": "<which user journey step this link represents>"
                }}
            ],
            "api_dependencies": [
                {{"endpoint": "<path>", "method": "<GET|POST|PUT|DELETE>", "purpose": "<desc>"}}
            ],
            "data_dependencies": [
                {{"entity": "<Entity>", "operation": "<create|read|update|delete>"}}
            ],
            "layout": "<default|sidebar|fullwidth>",
            "auth_required": <true|false>
        }}
    ],
    "shared_sections": [
        {{
            "name": "<SharedSection e.g. Navbar, Footer>",
            "type": "<header|nav|footer>",
            "description": "<purpose>",
            "links": [
                {{"label": "<text>", "target_page": "<PageName>.html"}}
            ]
        }}
    ],
    "theme_file": "frontend/theme/theme.css",
    "routing": {{"<PageName>.html": "<description of the page>"}}
}}
"""


THEME_ONLY_RESKIN = """\
The global theme has been updated.  Re-skin the existing frontend mockup pages
to match the new theme WITHOUT changing page structure, sections, navigation
links, or layout.  Only update descriptions and content hints that reference
theme tokens (colours, typography, spacing, etc.).  The shared theme CSS file
at frontend/theme/theme.css will be regenerated separately.

NEW THEME:
{theme}

EXISTING FRONTEND PAGES:
{existing_frontend}

Return JSON in the same structure as the existing frontend, with only
style-related descriptions updated to match the new theme.
"""


def _is_theme_only(state: DesignState) -> bool:
    """Return True when every requested change is an update_theme."""
    changes = state.get("changes") or state.get("impact_analysis", {}).get("changes", [])
    return bool(changes) and all(c.get("change_type") == "update_theme" for c in changes)


async def ux_ui_designer(state: DesignState) -> dict:
    """Design standalone HTML mockup pages with shared theme and journey links."""
    existing = state.get("existing_design")

    # Theme-only change: re-skin existing pages, don't redesign from scratch
    if existing and _is_theme_only(state):
        prompt = THEME_ONLY_RESKIN.format(
            theme=_json_dump(state.get("theme", {})),
            existing_frontend=_json_dump(existing.get("frontend", {})),
        )
        result = await invoke_llm(prompt, "ux_ui_designer")
        return {"frontend": result}

    prompt = UX_UI_DESIGNER.format(
        requirements=_json_dump(state.get("requirements", {})),
        theme=_json_dump(state.get("theme", {})),
        user_journey=_json_dump(state.get("user_journey", {})),
        knowledge_graph=_json_dump(state.get("knowledge_graph", {})),
        changes=_json_dump(state.get("changes") or state.get("impact_analysis", {}).get("changes", [])),
    )
    result = await invoke_llm(prompt, "ux_ui_designer")
    return {"frontend": result}
