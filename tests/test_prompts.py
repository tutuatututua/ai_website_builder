"""Tests for the prompt templates."""

from pipeline.nodes.change_analyzer import CHANGE_ANALYZER_PROMPT
from pipeline.nodes.code_generator import BATCH_PROMPT
from pipeline.nodes.context_builder import (
    THEME_PROMPT,
    USER_JOURNEYS_PROMPT,
)
from pipeline.nodes.fix_loop import FIX_LOOP_PROMPT
from pipeline.nodes.requirement_analyzer import (
    INTENT_CHECK,
    REQUIREMENT_ANALYZER_FRESH,
    REQUIREMENT_ANALYZER_UPDATE,
)
from pipeline.nodes.system_architect import SYSTEM_ARCHITECT_PROMPT
from pipeline.nodes.ux_ui_designer import UX_UI_DESIGNER


ALL_TEMPLATES = {
    "INTENT_CHECK": INTENT_CHECK,
    "REQUIREMENT_ANALYZER_FRESH": REQUIREMENT_ANALYZER_FRESH,
    "REQUIREMENT_ANALYZER_UPDATE": REQUIREMENT_ANALYZER_UPDATE,
    "CHANGE_ANALYZER": CHANGE_ANALYZER_PROMPT,
    "THEME": THEME_PROMPT,
    "USER_JOURNEYS": USER_JOURNEYS_PROMPT,
    "UX_UI_DESIGNER": UX_UI_DESIGNER,
    "SYSTEM_ARCHITECT": SYSTEM_ARCHITECT_PROMPT,
    "CODE_GENERATOR": BATCH_PROMPT,
    "FIX_LOOP": FIX_LOOP_PROMPT,
}


class TestPromptTemplates:
    def test_all_templates_exist(self):
        assert len(ALL_TEMPLATES) == 10

    def test_all_templates_are_non_empty_strings(self):
        for name, template in ALL_TEMPLATES.items():
            assert isinstance(template, str), f"{name} is not a string"
            assert len(template) > 50, f"{name} is too short"

    def test_all_templates_request_json_output(self):
        for name, template in ALL_TEMPLATES.items():
            assert "JSON" in template or "json" in template, (
                f"{name} does not mention JSON in output instructions"
            )

    def test_requirement_analyzer_has_placeholders(self):
        assert "{user_input}" in INTENT_CHECK
        assert "{existing_design}" in INTENT_CHECK

    def test_change_analyzer_has_placeholders(self):
        assert "{requirements}" in CHANGE_ANALYZER_PROMPT
        assert "{existing_design}" in CHANGE_ANALYZER_PROMPT

    def test_theme_prompt_has_placeholders(self):
        assert "{requirements}" in THEME_PROMPT
        assert "{existing}" in THEME_PROMPT
        assert "{impact}" in THEME_PROMPT

    def test_system_architect_covers_all_layers(self):
        for keyword in ["backend", "database", "project_structure", "dependencies"]:
            assert keyword.lower() in SYSTEM_ARCHITECT_PROMPT.lower(), (
                f"SYSTEM_ARCHITECT_PROMPT does not reference {keyword}"
            )
