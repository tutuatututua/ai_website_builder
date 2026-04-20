from __future__ import annotations

import json
import time

import structlog
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

logger = structlog.get_logger()

MAX_CONTINUATIONS = 3

CONTINUE_PROMPT = (
    "Your previous response was truncated. "
    "Continue EXACTLY where you left off. "
    "Do NOT repeat any text already produced. "
    "Do NOT wrap in markdown fences."
)


def _resolve_temperature() -> float:
    """Return the effective temperature for the configured model.

    Kimi-series models only accept temperature=1; override silently.
    """
    if settings.llm_model.lower().startswith("kimi-"):
        logger.info(
            "llm_temperature_adjusted",
            model=settings.llm_model,
            requested_temperature=settings.llm_temperature,
            applied_temperature=1,
        )
        return 1.0
    return settings.llm_temperature


def get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.llm_model,
        temperature=_resolve_temperature(),
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model_kwargs={"response_format": {"type": "json_object"}},
    )


def _strip_fences(text: str) -> str:
    """Remove stray markdown fences from LLM output."""
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    return text


def _is_truncated(response: AIMessage) -> bool:
    """Detect whether the LLM response was cut short by the output token limit."""
    meta = getattr(response, "response_metadata", {}) or {}
    finish = meta.get("finish_reason", "")
    if finish == "length":
        return True
    content = _strip_fences(response.content or "")
    content = content.rstrip()
    if not content:
        return False
    # Incomplete JSON: doesn't end with a closing brace/bracket
    return content[-1] not in ("}", "]")


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    reraise=True,
)
async def invoke_llm(prompt: str, node_name: str, system: str | None = None) -> dict:
    """Call the LLM with *prompt* and return the parsed JSON dict.

    If the response is truncated (output token limit), the partial output
    is fed back as conversation context and the LLM is asked to continue.
    Up to MAX_CONTINUATIONS continuation rounds are attempted before
    giving up.

    Retries up to 3 times with exponential back-off on transient errors.
    """
    llm = get_llm()

    messages = []
    if system:
        messages.append(SystemMessage(content=system))
    messages.append(HumanMessage(content=prompt))

    logger.info(
        "llm_invoke_start",
        node=node_name,
        user_message=prompt,
    )

    total_prompt_tokens = 0
    total_completion_tokens = 0
    accumulated = ""

    start = time.perf_counter()

    for continuation in range(1 + MAX_CONTINUATIONS):
        response = await llm.ainvoke(messages)
        chunk: str = response.content or ""  # type: ignore[assignment]

        # Token usage
        usage = getattr(response, "usage_metadata", None) or {}
        total_prompt_tokens += usage.get("input_tokens", 0)
        total_completion_tokens += usage.get("output_tokens", 0)

        accumulated += chunk

        if not _is_truncated(response):
            break

        logger.warning(
            "llm_output_truncated",
            node=node_name,
            continuation=continuation + 1,
            accumulated_length=len(accumulated),
        )

        # Feed partial output back and ask to continue
        messages.append(AIMessage(content=chunk))
        messages.append(HumanMessage(content=CONTINUE_PROMPT))

    elapsed = time.perf_counter() - start

    logger.info(
        "llm_invoke_done",
        node=node_name,
        input_tokens=total_prompt_tokens,
        output_tokens=total_completion_tokens,
        total_tokens=total_prompt_tokens + total_completion_tokens,
        continuations=continuation,
        elapsed_seconds=round(elapsed, 3),
        raw_output=accumulated,
    )

    content = _strip_fences(accumulated)
    result = json.loads(content)
    return result


def _json_dump(obj: object) -> str:
    """Serialise *obj* to compact JSON (no whitespace) for use in LLM prompts."""
    return json.dumps(obj, separators=(",", ":"), default=str)


def _slim_existing_design(existing: dict) -> dict:
    """Return a compact summary of existing_design for change analysis / requirement extraction.

    Strips generated_files (full HTML/CSS content) and bulky section details —
    the LLM only needs structural metadata to understand what already exists.
    """
    frontend = existing.get("frontend", {})
    backend = existing.get("backend", {})
    kg = existing.get("knowledge_graph", {})
    theme = existing.get("theme", {})

    return {
        "version": existing.get("version"),
        "change_type": existing.get("change_type"),
        "pages": [
            {
                "name": p.get("name"),
                "file": p.get("file"),
                "auth_required": p.get("auth_required"),
                "layout": p.get("layout"),
            }
            for p in frontend.get("pages", [])
        ],
        "entities": [e.get("name") for e in kg.get("entities", [])],
        "theme": {
            "style": theme.get("style"),
            "color_palette": theme.get("color_palette"),
        },
        "api_endpoints": [
            f"{ep.get('method','').upper()} {ep.get('path','')}"
            for m in backend.get("modules", [])
            for ep in m.get("endpoints", [])
        ],
        "requirements": existing.get("requirements", {}),
    }
