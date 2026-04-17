from __future__ import annotations

import re

from pipeline.llm import invoke_llm, _json_dump, _slim_existing_design
from pipeline.state import DesignState

# ── Phase 1: cheap sufficiency check ────────────────────────────────────

INTENT_CHECK = """\
You are evaluating whether a user's input contains enough information to \
design a web application.  Analyse the input and decide if you can proceed.

USER INPUT:
{user_input}

CONVERSATION HISTORY (previous exchanges, if any):
{conversation_history}

EXISTING DESIGN (if incremental update):
{existing_design}

Return a JSON object with exactly these keys:
{{
    "sufficient": true | false,
    "confidence": "<high | medium | low>",
    "missing": ["<what information is still needed>", ...],
    "questions": ["<concise clarifying question to ask the user>", ...]
}}

Rules:
- Set "sufficient" to true ONLY when you have enough detail about the \
  core purpose, key features, and target users to design the application.
- For fresh builds, explicit page names, entity models, tech stack choices, \
    branding preferences, and non-functional requirements are helpful but NOT \
    required to proceed.
- When "sufficient" is false, provide the questions that would \
  fill the biggest gaps.
- Ask at most 3 concise, high-impact clarification questions.
- List only blocking gaps in "missing"; do not include nice-to-have details.
- For incremental updates with an existing design, the bar is lower — \
    even a short instruction like "add a blog page" is sufficient when the \
    target of the change is clear.
- Return compact JSON only. Each question must be 15 words or fewer. No prose outside the JSON object.
"""

# ── Phase 2a: requirement gathering for FRESH BUILDS ────────────────────

REQUIREMENT_ANALYZER_FRESH = """\
You are a senior product manager gathering requirements for a brand-new web application.
Extract ONLY what the user has explicitly stated — do NOT infer or assume anything.
For fields the user has not mentioned, set them to null or an empty list.

USER INPUT:
{user_input}

CONVERSATION HISTORY:
{conversation_history}

Return a JSON object with exactly these keys:
{{
    "project_name": "<explicitly stated project name, or a short descriptive name derived from the stated purpose>",
    "description": "<one paragraph describing what the website is and does, or null if not enough info>",
    "user_intent": "<a detailed paragraph synthesised from the conversation history and the current input that rewrites the user's full intention — spell out what the user wants to build, the core purpose, who it is for, and what the expected outcome looks like, so that a downstream agent with no access to the history can fully understand the project>",
    "target_users": "<explicitly stated target users or null>",
    "features": ["<only explicitly mentioned features>", ...],
    "pages": ["<only explicitly mentioned pages>", ...],
    "user_roles": ["<only explicitly mentioned roles>", ...],
    "data_entities": ["<only explicitly mentioned entities>", ...],
    "business_rules": ["<only explicitly mentioned rules>", ...],
    "integrations": ["<only explicitly mentioned services or APIs>", ...],
    "tech_stack": {{
        "frontend": "<stated preference or null>",
        "backend": "<stated preference or null>",
        "database": "<stated preference or null>"
    }},
    "branding": {{
        "tone": "<stated preference or null>",
        "color_preference": "<stated preference or null>",
        "style": "<stated preference or null>"
    }},
    "non_functional": {{
        "performance": "<stated requirement or null>",
        "security": "<stated requirement or null>",
        "scalability": "<stated requirement or null>",
        "accessibility": "<stated requirement or null>"
    }},
    "constraints": ["<only explicitly mentioned constraints>", ...]
}}

Rules:
- For "description", write a concise paragraph explaining what the \
    website is and what it does.  This is a factual summary of the product, \
    not the user's request.
- For "user_intent", combine the conversation history and the latest user \
    input into a single, detailed paragraph that rewrites the user's full \
    intention.  Include: what the user wants to build, the core purpose, \
    key capabilities, target audience, and expected outcome.  Do NOT just \
    echo the user's words — synthesise and expand so that a downstream \
    agent with no access to the history can fully understand the project.
- Use the conversation history to recover information the user already \
    stated earlier.
- If the user did not explicitly name the project, generate a concise 2-4 word
    project name from the stated purpose and features instead of returning null.
- Do not invent page names from features. If the user described capabilities \
    but did not name pages, return an empty "pages" list.
- Keep labels close to the user's wording instead of expanding them with new \
    assumptions.
"""

# ── Phase 2b: delta extraction for INCREMENTAL UPDATES ──────────────────

REQUIREMENT_ANALYZER_UPDATE = """\
The user is requesting a change to an existing web application.
Extract only what is new, modified, or removed.

USER INPUT:
{user_input}

CONVERSATION HISTORY:
{conversation_history}

EXISTING DESIGN:
{existing_design}

Return a JSON object with exactly these keys:
{{
    "project_name": "<keep existing unless explicitly renamed>",
    "description": "<updated one-paragraph description of what the website is and does>",
    "user_intent": "<a detailed paragraph synthesised from the conversation history and the current input that rewrites the user's full intention — spell out what the user wants to achieve, the context behind the request, which parts of the app are affected, and what the expected outcome looks like>",
    "change_summary": "<one sentence summarising the specific change requested>",
    "features_added": ["<new feature>", ...],
    "features_modified": ["<changed feature>", ...],
    "features_removed": ["<removed feature>", ...],
    "pages_added": ["<page name>", ...],
    "pages_modified": ["<page name>", ...],
    "pages_removed": ["<page name>", ...],
    "user_roles": ["<full updated list>", ...],
    "data_entities": ["<full updated list>", ...],
    "business_rules": ["<full updated list>", ...],
    "integrations": ["<full updated list>", ...],
    "branding": {{
        "tone": "<string>",
        "color_preference": "<string>",
        "style": "<string>"
    }},
    "non_functional": {{
        "performance": "<string>",
        "security": "<string>",
        "scalability": "<string>",
        "accessibility": "<string>"
    }},
    "_target": "<the specific page, feature, or entity being changed>"
}}

Rules:
- For "user_intent", combine the conversation history and the latest \
    user input into a single, detailed paragraph that rewrites the user's \
    full intention.  Include: what should change, which pages/features/ \
    entities are affected, and what the desired end-state looks like. \
    Do NOT just echo the user's words — synthesise and expand so that a \
    downstream agent with no access to the history can understand the \
    complete request.
- For "description", update the existing website description to reflect \
    the changes.  This is a factual summary of the product, not the user's \
    request.
- Use the existing design as the source of truth for unchanged values.
- Populate *_added, *_modified, and *_removed only with changes explicitly \
    requested or clearly implied by the user's instruction.
- For "user_roles", "data_entities", "business_rules", \
    "integrations", "branding", and "non_functional", return the full \
    updated value by preserving existing data when unchanged and updating only \
    what the user actually changed.
- Do not invent new pages, roles, entities, integrations, or policies.
- Set "_target" to the specific thing being changed, or null if the target \
    is not clear.
"""


_PROJECT_NAME_STOP_WORDS = {
    "a",
    "an",
    "and",
    "app",
    "application",
    "build",
    "create",
    "for",
    "in",
    "of",
    "platform",
    "site",
    "system",
    "that",
    "the",
    "to",
    "web",
    "website",
    "with",
}


def _ensure_project_name(result: dict, user_input: str) -> dict:
    if result.get("project_name"):
        return result

    source_text = " ".join(
        str(value)
        for value in [result.get("description"), user_input]
        if value
    )
    tokens = re.findall(r"[A-Za-z0-9]+", source_text)
    keywords: list[str] = []
    for token in tokens:
        lowered = token.lower()
        if lowered in _PROJECT_NAME_STOP_WORDS or len(lowered) < 3:
            continue
        if lowered not in keywords:
            keywords.append(lowered)
        if len(keywords) == 3:
            break

    if keywords:
        project_name = " ".join(word.capitalize() for word in keywords)
        if keywords[-1] not in {"app", "hub", "portal", "studio", "dashboard"}:
            project_name = f"{project_name} App"
    else:
        project_name = "Web App"

    return {
        **result,
        "project_name": project_name,
    }


async def requirement_analyzer(state: DesignState) -> dict:
    """Two-phase requirement analysis: check sufficiency first, then extract."""
    existing = _json_dump(_slim_existing_design(state["existing_design"])) if state.get("existing_design") else "null"
    history = _json_dump(state.get("conversation_history", [])) or "[]"

    # ── Phase 1: intent / sufficiency check (cheap) ─────────────────────
    check_prompt = INTENT_CHECK.format(
        user_input=state["user_input"],
        conversation_history=history,
        existing_design=existing,
    )
    check = await invoke_llm(check_prompt, "requirement_analyzer:intent_check")

    if not check.get("sufficient", False):
        return {
            "clarification_needed": True,
            "clarification_questions": check.get("questions", ["Could you provide more details about what you'd like to build?"]),
        }

    # ── Phase 2: full extraction (only when sufficient) ─────────────────
    is_fresh = not state.get("existing_design")

    if is_fresh:
        prompt = REQUIREMENT_ANALYZER_FRESH.format(
            user_input=state["user_input"],
            conversation_history=history,
        )
        node_tag = "requirement_analyzer:fresh"
    else:
        prompt = REQUIREMENT_ANALYZER_UPDATE.format(
            user_input=state["user_input"],
            conversation_history=history,
            existing_design=existing,
        )
        node_tag = "requirement_analyzer:update"

    result = await invoke_llm(prompt, node_tag)

    # ── Phase 3 (fresh only): reject if critical fields are still null ────
    if is_fresh:
        result = _ensure_project_name(result, state["user_input"])
        CRITICAL_FIELDS = ["target_users", "features"]
        missing = [f for f in CRITICAL_FIELDS if not result.get(f)]
        if missing:
            questions = [
                f"Could you tell me more about the {f.replace('_', ' ')}?"
                for f in missing
            ]
            return {
                "clarification_needed": True,
                "clarification_questions": questions,
            }

    return {
        "requirements": result,
        "clarification_needed": False,
        "clarification_questions": [],
    }
