from __future__ import annotations

import uuid
from typing import Optional

import structlog

from pipeline.graph import create_pipeline

logger = structlog.get_logger()


class DesignService:
    """Orchestrates the LangGraph design pipeline."""

    def __init__(self) -> None:
        self._pipeline = create_pipeline()

    async def generate_design(
        self,
        user_input: str,
        existing_design: Optional[dict] = None,
    ) -> dict:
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

        logger.info("design_session_done", session=session_id)
        return result.get("design_output", {})
