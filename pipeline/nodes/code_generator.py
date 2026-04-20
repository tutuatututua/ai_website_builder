"""Step 6 – Code Generator.

Generates source-code files by batching related files into groups
(one LLM call per batch), then retries any files that came back empty.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict

import structlog

from pipeline.llm import invoke_llm, _json_dump
from pipeline.state import DesignState

logger = structlog.get_logger()

MAX_RETRIES = 2

# ── prompts ─────────────────────────────────────────────────────────────

BATCH_PROMPT = """\
Generate the complete source code for ALL files listed below.
Each HTML page must be a standalone mockup that opens directly in a browser.
All pages must link to a shared theme CSS via <link rel="stylesheet" href="../theme/theme.css">.
Pages must include <a href> navigation links to other pages based on the user journey flow.
Do NOT use any JavaScript framework — use only plain HTML and CSS.

FILES TO GENERATE:
{file_list}

PROJECT CONTEXT (use for structure, theme tokens, and cross-page links):
  Requirements: {requirements}
  Frontend design: {frontend}
  Backend API: {backend}
  Theme: {theme}
  Dependencies: {dependencies}

Rules:
- Each HTML file must be fully self-contained (except the shared theme CSS link).
- Each HTML page must include an embedded <style> block for page-specific CSS
  (layout, spacing, visual polish) that references the CSS custom properties
  defined in theme.css (e.g. var(--primary), var(--font-body), var(--spacing)).
  The result must look like a properly styled, visually complete mockup page.
- Include realistic placeholder content (mock data, lorem ipsum, and real images from Unsplash using URLs like https://images.unsplash.com/photo-PHOTO_ID?w=WIDTH&h=HEIGHT&fit=crop — search for relevant photo IDs that match the content subject, e.g. snacks, food, products).
- Navigation between pages must use relative <a href="OtherPage.html"> links.
- Do NOT generate theme.css — it is handled separately.
- Do NOT include markdown fencing or commentary.

Return JSON:
{{
    "files": [
        {{
            "path": "<exact path from the list above>",
            "language": "<language>",
            "content": "<full source code as a single string>"
        }}
    ]
}}
"""

SINGLE_FILE_PROMPT = """\
Generate the complete source code for the file described below.
If this is an HTML page, it must be a standalone mockup that opens directly
in a browser, linking to the shared theme CSS via <link rel="stylesheet" href="../theme/theme.css">.
Include <a href> navigation links to other pages based on the user journey.
If this is a CSS file, define CSS custom properties and base styles matching the theme.
Do NOT use any JavaScript framework — use only plain HTML and CSS.

FILE:
  path: {file_path}
  language: {language}
  description: {description}

PROJECT CONTEXT:
  Requirements: {requirements}
  Frontend design: {frontend}
  Backend API: {backend}
  Theme: {theme}
  Dependencies: {dependencies}

Rules:
- Each HTML page must be fully self-contained (except the shared theme CSS link).
- Each HTML page must include an embedded <style> block for page-specific CSS
  (layout, spacing, visual polish) that uses var(--primary), var(--font-body), etc.
  from theme.css. The result must look like a properly styled mockup page.
- If this is a CSS file, define all CSS custom properties and base element styles.
- Include realistic placeholder content with real Unsplash images (https://images.unsplash.com/photo-PHOTO_ID?w=WIDTH&h=HEIGHT&fit=crop) that visually match the content subject.
- Navigation links must use relative <a href="OtherPage.html"> paths.
- Do NOT include markdown fencing or commentary.

Return JSON:
{{
    "path": "{file_path}",
    "language": "{language}",
    "content": "<full source code as a single string>"
}}
"""

THEME_CSS_PROMPT = """\
Generate the shared theme CSS file for the web application.
This file defines CSS custom properties and base element styles only.
Do NOT generate HTML. Do NOT include markdown fencing or commentary.

FILE: frontend/theme/theme.css

THEME SPECIFICATION:
{theme}

PROJECT NAME: {project_name}

Requirements:
- Define CSS custom properties on :root matching every color, typography, spacing, and layout token in the spec.
  Use these variable names: --primary, --secondary, --accent, --background, --surface,
  --text-primary, --text-secondary, --error, --success, --warning,
  --font-heading, --font-body, --font-size-base, --line-height, --spacing,
  --max-width, --container-padding, --border-radius.
  Also define: --shadow-sm, --shadow-md, --shadow-lg, --transition-fast, --transition-base,
  --gradient-primary (a CSS gradient using --primary and --secondary), --overlay.
- Add base element styles for: body, h1–h6, p, a, button, input, select, textarea, form, table, thead, tbody, tr, th, td, ul, ol, li.
- All styles must use the custom properties defined above (e.g. color: var(--text-primary)).
- Buttons must have: background using var(--gradient-primary), border-radius var(--border-radius),
  box-shadow var(--shadow-sm), transition var(--transition-fast), and a :hover state with
  box-shadow var(--shadow-md) and a subtle translateY(-1px) transform.
- Inputs and textareas must have: border 1px solid with a muted color, border-radius var(--border-radius),
  a :focus state with border-color var(--primary) and box-shadow 0 0 0 3px with primary color at 20% opacity.
- Links must have color var(--primary) and a smooth color transition on :hover.
- Body must set font-family var(--font-body), background var(--background), color var(--text-primary),
  line-height var(--line-height), and -webkit-font-smoothing: antialiased.
- Headings (h1–h6) must use font-family var(--font-heading), font-weight 700, and tight line-height.
- Do NOT include any page layout, grid, or component-specific CSS.

Return JSON:
{{
    "path": "frontend/theme/theme.css",
    "language": "css",
    "content": "<complete CSS as a single string>"
}}
"""

THEME_CSS_SYSTEM = """\
You are a senior UI/UX designer and CSS architect with 10+ years of experience building \
beautiful, production-quality design systems. You have deep expertise in visual hierarchy, \
colour theory, typography, and micro-interactions. Your CSS is clean, consistent, and \
leverages modern techniques (CSS custom properties, smooth transitions, layered box-shadows, \
subtle gradients) to produce interfaces that feel polished and professional. \
You never produce plain or flat designs — every element has intentional depth, rhythm, and contrast.\
"""


# ── helpers ─────────────────────────────────────────────────────────────

def _group_key(path: str) -> str:
    """Derive a batch group from the file path.

    Pages are individual HTML files (frontend/pages/Home.html) so each
    page gets its own batch with only its own context.  The theme CSS
    goes into a separate batch.  Other files use the top two directory
    levels.
    """
    parts = path.replace("\\", "/").split("/")
    # e.g. "frontend/pages/Home.html"  → "frontend/pages/Home.html"
    #      "frontend/theme/theme.css"   → "frontend/theme"
    #      "package.json"               → "root"
    if len(parts) >= 3 and parts[1] == "pages":
        return path.replace("\\", "/")
    if len(parts) >= 2:
        return "/".join(parts[:2])
    return "root"


def _format_file_list(specs: list[dict]) -> str:
    lines = []
    for i, f in enumerate(specs, 1):
        lines.append(
            f"  {i}. path: {f['path']}\n"
            f"     language: {f.get('language', 'ts')}\n"
            f"     description: {f.get('description', '')}"
        )
    return "\n".join(lines)


def _extract_page_names(specs: list[dict]) -> set[str]:
    """Extract page names from file specs (e.g. 'Home' from 'frontend/pages/Home.html')."""
    names: set[str] = set()
    for spec in specs:
        parts = spec["path"].replace("\\", "/").split("/")
        if len(parts) >= 3 and parts[1] == "pages":
            # "frontend/pages/Home.html" → "Home"
            names.add(parts[2].rsplit(".", 1)[0])
    return names


_REQUIREMENTS_KEYS_FOR_CODEGEN = {"project_name", "description", "features", "pages", "branding"}
_THEME_KEYS_FOR_CODEGEN = {"style", "color_palette", "typography", "layout_rules"}


def _build_filtered_context(specs: list[dict], state: DesignState) -> dict:
    """Build LLM context filtered to only the data relevant to *specs*.

    For page files the context includes only those pages and the backend
    endpoints they actually depend on (via ``api_dependencies`` produced by
    ``ux_ui_designer``).  Non-page files (theme CSS, shared sections, …)
    receive shared_sections / routing but no backend.
    """
    frontend = state.get("frontend", {})
    backend = state.get("backend", {})
    page_names = _extract_page_names(specs)

    all_pages = frontend.get("pages", [])

    # Pick only the pages this batch needs
    if page_names:
        relevant_pages = [p for p in all_pages if p.get("name") in page_names]
    else:
        # Non-page files (shared components, root layout, etc.)
        relevant_pages = []

    # Gather API deps declared by the relevant pages
    needed_apis: set[tuple[str, str]] = set()
    for page in relevant_pages:
        for dep in page.get("api_dependencies", []):
            needed_apis.add((dep.get("method", ""), dep.get("endpoint", "")))

    # Filter backend to only matching endpoints
    filtered_backend: dict = {}
    if needed_apis:
        relevant_modules = []
        for module in backend.get("modules", []):
            matching = [
                ep for ep in module.get("endpoints", [])
                if (ep.get("method", ""), ep.get("path", "")) in needed_apis
            ]
            if matching:
                relevant_modules.append({**module, "endpoints": matching})
        if relevant_modules:
            filtered_backend = {
                "modules": relevant_modules,
                "middleware": backend.get("middleware", []),
                "auth_strategy": backend.get("auth_strategy", ""),
            }

    filtered_frontend = {
        "pages": relevant_pages,
        "shared_sections": frontend.get("shared_sections", []),
        "theme_file": frontend.get("theme_file", "frontend/theme/theme.css"),
        "routing": frontend.get("routing", {}),
    }

    reqs = state.get("requirements", {})
    slim_reqs = {k: v for k, v in reqs.items() if k in _REQUIREMENTS_KEYS_FOR_CODEGEN and v}
    theme = state.get("theme", {})
    slim_theme = {k: v for k, v in theme.items() if k in _THEME_KEYS_FOR_CODEGEN}

    return {
        "requirements": _json_dump(slim_reqs),
        "frontend": _json_dump(filtered_frontend),
        "backend": _json_dump(filtered_backend),
        "theme": _json_dump(slim_theme),
        "dependencies": _json_dump(state.get("dependencies", {})),
    }


async def _generate_batch(
    specs: list[dict],
    context: dict,
    label: str,
) -> list[dict]:
    """Generate code for a batch of related files in one LLM call."""
    try:
        prompt = BATCH_PROMPT.format(
            file_list=_format_file_list(specs),
            **context,
        )
        result = await invoke_llm(prompt, f"code_generator/{label}")
        return result.get("files", [])
    except Exception:
        logger.error("code_generator_batch_failed", batch=label, exc_info=True)
        return []


def _is_theme_css(specs: list[dict]) -> bool:
    return len(specs) == 1 and specs[0].get("path", "").replace("\\", "/") == "frontend/theme/theme.css"


async def _generate_theme_css(spec: dict, state: DesignState) -> dict:
    """Generate theme.css using a CSS-only prompt with minimal context."""
    theme = state.get("theme", {})
    slim_theme = {k: v for k, v in theme.items() if k in _THEME_KEYS_FOR_CODEGEN}
    project_name = state.get("requirements", {}).get("project_name", "Web App")
    try:
        prompt = THEME_CSS_PROMPT.format(
            theme=_json_dump(slim_theme),
            project_name=project_name,
        )
        result = await invoke_llm(prompt, "code_generator/frontend/theme", system=THEME_CSS_SYSTEM)
        return {
            "path": result.get("path", spec["path"]),
            "language": "css",
            "content": result.get("content", ""),
        }
    except Exception:
        logger.error("code_generator_theme_css_failed", exc_info=True)
        return {"path": spec["path"], "language": "css", "content": ""}


async def _generate_single(spec: dict, context: dict) -> dict:
    """Retry fallback: generate a single file."""
    try:
        prompt = SINGLE_FILE_PROMPT.format(
            file_path=spec["path"],
            language=spec.get("language", "ts"),
            description=spec.get("description", ""),
            **context,
        )
        result = await invoke_llm(prompt, f"code_generator/retry/{spec['path']}")
        return {
            "path": result.get("path", spec["path"]),
            "language": result.get("language", spec.get("language", "ts")),
            "content": result.get("content", ""),
        }
    except Exception:
        logger.error("code_generator_retry_failed", file=spec["path"], exc_info=True)
        return {"path": spec["path"], "language": spec.get("language", "ts"), "content": ""}


# ── main node ───────────────────────────────────────────────────────────

async def code_generator(state: DesignState) -> dict:
    """Generate source files in batches, then retry any missing/empty ones."""
    project_structure = state.get("project_structure", [])

    # Only generate frontend files — backend/API/database are context only
    project_structure = [
        f for f in project_structure
        if f.get("path", "").replace("\\", "/").startswith("frontend/")
    ]

    if not project_structure:
        logger.warning("code_generator_no_files")
        return {"generated_files": []}

    # Build a lookup for expected files
    spec_by_path = {f["path"]: f for f in project_structure}

    # ── Phase 1: batch generation ───────────────────────────────────────
    groups: dict[str, list[dict]] = defaultdict(list)
    for f in project_structure:
        groups[_group_key(f["path"])].append(f)

    batch_tasks = {
        label: asyncio.create_task(
            _generate_theme_css(specs[0], state)
            if _is_theme_css(specs)
            else _generate_batch(specs, _build_filtered_context(specs, state), label)
        )
        for label, specs in groups.items()
    }

    generated: dict[str, dict] = {}
    for label, task in batch_tasks.items():
        raw = await task
        # _generate_theme_css returns a single dict; _generate_batch returns a list
        file_results = [raw] if isinstance(raw, dict) else raw
        for file_result in file_results:
            path = file_result.get("path", "")
            content = file_result.get("content", "")
            if path and content and content.strip():
                generated[path] = file_result

    logger.info(
        "code_generator_batch_done",
        total=len(project_structure),
        generated=len(generated),
        batches=len(groups),
    )

    # ── Phase 2: retry missing / empty files individually ───────────────
    missing = [spec_by_path[p] for p in spec_by_path if p not in generated]

    for attempt in range(1, MAX_RETRIES + 1):
        if not missing:
            break
        logger.info("code_generator_retry", attempt=attempt, missing=len(missing))
        retry_tasks = [
            asyncio.create_task(
                _generate_theme_css(spec, state)
                if _is_theme_css([spec])
                else _generate_single(spec, _build_filtered_context([spec], state))
            )
            for spec in missing
        ]
        retry_results = await asyncio.gather(*retry_tasks)
        still_missing = []
        for spec, result in zip(missing, retry_results):
            if result.get("content", "").strip():
                generated[result["path"]] = result
            else:
                still_missing.append(spec)
        missing = still_missing

    if missing:
        logger.warning(
            "code_generator_unrecoverable",
            files=[s["path"] for s in missing],
        )

    # ── Assemble final list in project_structure order ──────────────────
    all_files = []
    for f in project_structure:
        path = f["path"]
        all_files.append(
            generated.get(path, {"path": path, "language": f.get("language", "ts"), "content": ""})
        )

    logger.info(
        "code_generator_done",
        total_files=len(project_structure),
        generated=len(generated),
        failed=len(project_structure) - len(generated),
    )

    return {"generated_files": all_files}
