"""Step 5 – System Architect.

Merges the old system_architect, api_designer, and database_designer into a
single LLM call that outputs the backend architecture, fully-specified API
endpoints, database schema, and the project file-tree for code generation.
"""
from __future__ import annotations

from pipeline.llm import invoke_llm, _json_dump
from pipeline.state import DesignState

SYSTEM_ARCHITECT_PROMPT = """\
Design the complete system architecture, REST API, and database for the
web application in a SINGLE pass.

Architecture rules:
  - Node.js backend with modular structure: backend/modules/{{feature}}/
  - Entities → Database tables (normalised, referential integrity)
  - Every frontend API dependency must have a matching endpoint
  - Backend, API, and database are DESIGN CONTEXT ONLY — do NOT generate code for them
  - project_structure must ONLY contain frontend files:
      * One shared theme CSS file: frontend/theme/theme.css
      * One standalone HTML file per page: frontend/pages/{{PageName}}.html
  - Each HTML page is a self-contained mockup that opens directly in a browser
  - All pages link to frontend/theme/theme.css via a relative path (../theme/theme.css)
  - Pages link to each other with plain <a href> tags based on user journeys

REQUIREMENTS:
{requirements}

FRONTEND DESIGN:
{frontend}

KNOWLEDGE GRAPH:
{knowledge_graph}

CHANGE TYPE: {change_type}

EXISTING BACKEND (for incremental updates):
{existing_backend}

EXISTING DATABASE (for migrations):
{existing_database}

Return JSON:
{{
    "backend": {{
        "modules": [
            {{
                "name": "<module_name>",
                "entity": "<Entity>",
                "endpoints": [
                    {{
                        "path": "<api path>",
                        "method": "<GET|POST|PUT|DELETE>",
                        "description": "<desc>",
                        "request_body": {{}},
                        "response_schema": {{}},
                        "auth_required": <true|false>,
                        "rate_limited": <true|false>
                    }}
                ],
                "services": ["<service function>"],
                "dependencies": ["<other module>"]
            }}
        ],
        "middleware": ["cors", "auth", "rateLimit", "errorHandler"],
        "auth_strategy": "<jwt|session|oauth>",
        "shared_services": ["logger", "mailer"]
    }},
    "database": {{
        "tables": [
            {{
                "name": "<table_name>",
                "sql": "CREATE TABLE <table_name> (\\n  id SERIAL PRIMARY KEY,\\n  <col> <TYPE> [NOT NULL] [DEFAULT <val>] [UNIQUE] [REFERENCES <table>(id)],\\n  ...\\n);"
            }}
        ]
    }},
    "project_structure": [
        {{
            "path": "frontend/theme/theme.css",
            "language": "css",
            "description": "Shared theme CSS (color palette, typography, spacing, component styles)"
        }},
        {{
            "path": "frontend/pages/<PageName>.html",
            "language": "html",
            "description": "<standalone mockup page that opens in a browser>"
        }}
    ],
    "dependencies": {{
        "frontend": {{}},
        "backend": {{"<package>": "<pinned version>"}}
    }}
}}
"""


def _slim_frontend_for_architect(frontend: dict) -> dict:
    """Strip section/content details — architect only needs page names + API deps."""
    return {
        "pages": [
            {
                "name": p.get("name"),
                "file": p.get("file"),
                "api_dependencies": p.get("api_dependencies", []),
                "data_dependencies": p.get("data_dependencies", []),
                "auth_required": p.get("auth_required"),
            }
            for p in frontend.get("pages", [])
        ],
        "routing": frontend.get("routing", {}),
    }


async def system_architect(state: DesignState) -> dict:
    """Design backend, API, database, and project structure in one call."""
    existing = state.get("existing_design")
    changes = state.get("changes") or state.get("impact_analysis", {}).get("changes", [])

    # Theme-only change: backend/db are unaffected, carry forward
    if existing and changes and all(c.get("change_type") == "update_theme" for c in changes):
        return {
            "backend": existing.get("backend", {}),
            "database": existing.get("database", {}),
            "project_structure": existing.get("project_structure", []),
        }

    prompt = SYSTEM_ARCHITECT_PROMPT.format(
        requirements=_json_dump(state.get("requirements", {})),
        frontend=_json_dump(_slim_frontend_for_architect(state.get("frontend", {}))),
        knowledge_graph=_json_dump(state.get("knowledge_graph", {})),
        change_type=state.get("change_type", "new_project"),
        existing_backend=_json_dump(existing.get("backend", {})) if existing else "null",
        existing_database=_json_dump(existing.get("database", {})) if existing else "null",
    )
    result = await invoke_llm(prompt, "system_architect")

    project_structure = result.get("project_structure", [])

    # Guarantee the shared theme CSS is always present — the LLM sometimes omits it
    _THEME_CSS = {
        "path": "frontend/theme/theme.css",
        "language": "css",
        "description": "Shared theme CSS (color palette, typography, spacing, component styles)",
    }
    if not any(f.get("path") == _THEME_CSS["path"] for f in project_structure):
        project_structure = [_THEME_CSS] + project_structure

    return {
        "backend": result.get("backend", {}),
        "database": result.get("database", {}),
        "project_structure": project_structure,
        "dependencies": result.get("dependencies", {}),
    }
