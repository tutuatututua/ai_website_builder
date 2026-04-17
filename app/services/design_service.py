from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

import structlog

from app.config import settings
from pipeline.graph import create_pipeline

logger = structlog.get_logger()


# ── Per-session file helpers ─────────────────────────────────────────────────

def _session_dir(session_id: str) -> str:
    return os.path.join(settings.output_dir, session_id)


def write_generated_files(design_output: dict, session_id: str) -> list[str]:
    """Write generated_files into output/{session_id}/{path}.

    Returns the list of absolute file paths written.
    """
    files = design_output.get("generated_files", [])
    if not files:
        return []

    base = _session_dir(session_id)
    written: list[str] = []
    for f in files:
        rel_path = f.get("path", "")
        content = f.get("content", "")
        if not rel_path or not content or not content.strip():
            continue
        full_path = os.path.join(base, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as fp:
            fp.write(content)
        written.append(full_path)

    logger.info("generated_files_written", count=len(written), session=session_id)
    return written


def save_session(design_output: dict, user_input: str, session_id: str) -> None:
    """Write session.json into output/{session_id}/."""
    if not design_output:
        return
    base = _session_dir(session_id)
    os.makedirs(base, exist_ok=True)
    project_name = (
        design_output.get("requirements", {}).get("project_name")
        or (user_input[:60] + ("…" if len(user_input) > 60 else ""))
        or session_id
    )
    payload = {
        "id": session_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "project_name": project_name,
        "user_input": user_input,
        "design": design_output,
    }
    path = os.path.join(base, "session.json")
    try:
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(payload, fp)
        logger.info("session_saved", path=path)
    except Exception as exc:
        logger.warning("session_save_failed", error=str(exc))


# ── Session listing / loading ────────────────────────────────────────────────

def list_sessions() -> list[dict]:
    """Scan output/ for session subfolders and return summary list (newest first)."""
    base = settings.output_dir
    if not os.path.isdir(base):
        return []

    sessions: list[dict] = []
    for name in os.listdir(base):
        sub = os.path.join(base, name)
        meta_path = os.path.join(sub, "session.json")
        if not os.path.isdir(sub) or not os.path.isfile(meta_path):
            continue
        try:
            with open(meta_path, encoding="utf-8") as fp:
                data = json.load(fp)
            sessions.append({
                "id": data.get("id", name),
                "timestamp": data.get("timestamp", ""),
                "project_name": data.get("project_name", name),
                "partial": data.get("design", {}).get("partial", False),
                "user_input": data.get("user_input", ""),
            })
        except Exception:
            continue

    sessions.sort(key=lambda s: s["timestamp"], reverse=True)
    return sessions


def load_session(session_id: str) -> dict | None:
    """Load output/{session_id}/session.json. Returns None if not found."""
    path = os.path.join(_session_dir(session_id), "session.json")
    try:
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("session_load_failed", session=session_id, error=str(exc))
        return None


# ── DesignService ─────────────────────────────────────────────────────────────

class DesignService:
    """Orchestrates the LangGraph design pipeline."""

    def __init__(self) -> None:
        self._pipeline = create_pipeline()

    async def generate_design(
        self,
        user_input: str,
        existing_design: Optional[dict] = None,
    ) -> tuple[dict, str]:
        """Run the pipeline and return (design_output, session_id)."""
        session_id = uuid.uuid4().hex[:12]
        logger.info(
            "design_session_start",
            session=session_id,
            has_existing=existing_design is not None,
        )

        initial_state = {
            "user_input": user_input,
            "existing_design": existing_design,
            "change_type": "",
            "requirements": {},
            "changes": [],
            "impact_analysis": {},
            "theme": {},
            "user_journey": {},
            "knowledge_graph": {},
            "frontend": {},
            "backend": {},
            "database": {},
            "project_structure": [],
            "dependencies": {},
            "generated_files": [],
            "test_results": {},
            "fix_instructions": [],
            "design_output": {},
            "validation_errors": [],
            "fix_attempts": 0,
        }

        config = {"configurable": {"thread_id": session_id}}
        result = await self._pipeline.ainvoke(initial_state, config)

        design_output = result.get("design_output", {})
        if design_output:
            write_generated_files(design_output, session_id)
            save_session(design_output, user_input, session_id)

        logger.info("design_session_done", session=session_id)
        return design_output, session_id
