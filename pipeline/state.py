from __future__ import annotations

from typing import Optional

from typing_extensions import TypedDict


class DesignState(TypedDict, total=False):
    """Typed state flowing through the LangGraph pipeline."""

    # --- inputs ---
    user_input: str                     # "I want a task management app with ..."
    existing_design: Optional[dict]     # full previous design_output dict (or None for first build)
    conversation_history: list          # [{"role": "user"|"system", "content": "..."}, ...]

    # --- step 1: routing / requirement analysis ---
    clarification_needed: bool          # True → pause pipeline & ask user
    clarification_questions: list       # ["What are the target users?", "Do you need auth?", ...]
    requirements: dict                  # {request_type, site_type, pages, features, brand, target_audience, ...}

    # --- step 2: change analyzer ---
    change_type: str                    # "new_project" | "add_page" | "update_page" | "delete_page" | ...
    changes: list                       # [{change_type, target, rationale}, ...]
    impact_analysis: dict               # {affected_pages, affected_entities, affected_apis,
                                        #  affected_journeys, theme_update_needed, journey_update_needed,
                                        #  graph_update_needed}

    # --- step 3: context builder (3 parallel sub-tasks) ---
    knowledge_graph: dict               # {entities: [{name, description, fields: [...]}],
                                        #  relationships: [{from_entity, to_entity, type, foreign_key}]}
    theme: dict                         # {style, color_palette: {primary, ...}, typography: {...},
                                        #  layout_rules: {...}, components: [...]}
    user_journey: dict                  # {user_personas: [...], journeys: [{name, persona, goal, steps}]}

    # --- step 4: UX/UI designer ---
    frontend: dict                      # {pages: [{name, file, sections, navigation_links,
                                        #   api_dependencies, data_dependencies, layout, auth_required}],
                                        #  shared_sections, theme_file, routing}

    # --- step 5: system architect (merged arch + API + DB) ---
    backend: dict                       # {modules: [{name, entity, endpoints: [{path, method, ...}],
                                        #   services, dependencies}], middleware, auth_strategy, shared_services}
    database: dict                      # {tables: [{name, columns, indexes}], migrations: [...]}
    project_structure: list             # [{path, language, description}, ...]
    dependencies: dict                  # {frontend: {pkg: version}, backend: {pkg: version}}

    # --- step 6: code generator ---
    generated_files: list               # [{path, language, content}, ...]

    # --- step 7: test suite (hardcoded) ---
    test_results: dict                  # {phase1_results, phase1_pass, overall_verdict}
    fix_instructions: list              # [{priority, affected_files, suggested_fix}, ...]

    # --- output ---
    design_output: dict                 # {version, change_type, theme, user_journey, knowledge_graph,
                                        #  frontend, backend, database, project_structure,
                                        #  generated_files, tests}

    # --- step 8: fix loop ---
    validation_errors: list             # ["Route /x not implemented in backend", ...]
    fix_attempts: int                   # counter, max 3 retries before giving up
