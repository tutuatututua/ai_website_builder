from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.design_service import save_session, write_generated_files
from pipeline.graph import create_pipeline

router = APIRouter()
logger = structlog.get_logger()

# Reuse a single compiled pipeline across all WebSocket sessions
_pipeline = create_pipeline()


async def _run_pipeline(
    websocket: WebSocket,
    user_input: str,
    existing_design: dict | None,
    conversation_history: list,
    session_id: str,
) -> dict:
    """Run the LangGraph pipeline and stream node progress.

    Returns the final state values dict.
    """
    initial_state = {
        "user_input": user_input,
        "existing_design": existing_design,
        "conversation_history": conversation_history,
        "clarification_needed": False,
        "clarification_questions": [],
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

    async for update in _pipeline.astream(
        initial_state, config, stream_mode="updates"
    ):
        for node_name, node_state in update.items():
            if node_name == "__start__":
                continue
            await websocket.send_json(
                {
                    "type": "node_complete",
                    "node": node_name,
                    "keys": list(node_state.keys()) if node_state else [],
                }
            )

    final_state = await _pipeline.aget_state(config)
    return final_state.values


@router.websocket("/ws/design")
async def design_websocket(websocket: WebSocket) -> None:
    """Stream LangGraph pipeline progress and final design over WebSocket.

    Supports a clarification loop: if the requirement_analyzer decides the
    user input is insufficient, it sends clarification questions back to the
    client and waits for the user to respond before re-running the pipeline.

    Message types sent to the client:
      - {"type": "session", "session_id": "..."}
      - {"type": "node_complete", "node": "...", "keys": [...]}
      - {"type": "clarification", "questions": [...]}
      - {"type": "complete", "design": {...}, "validation_errors": [...]}
      - {"type": "error", "message": "..."}
    """
    await websocket.accept()
    logger.info("ws_connected", client=str(websocket.client))
    try:
        data = await websocket.receive_json()
        user_input: str = data.get("user_input", "")
        existing_design = data.get("existing_design")
        logger.info("ws_received_input", input_length=len(user_input), preview=user_input[:120])

        session_id = uuid.uuid4().hex[:12]
        logger.info("ws_session_start", session=session_id)
        await websocket.send_json({"type": "session", "session_id": session_id})

        conversation_history: list = []

        # ── Clarification loop ──────────────────────────────────────────
        while True:
            # Append the latest user message to history
            conversation_history.append({"role": "user", "content": user_input})

            final = await _run_pipeline(
                websocket, user_input, existing_design,
                conversation_history, session_id,
            )

            if final.get("clarification_needed"):
                questions = final.get("clarification_questions", [])
                conversation_history.append({
                    "role": "system",
                    "content": "Asked for clarification: " + "; ".join(questions),
                })
                await websocket.send_json({
                    "type": "clarification",
                    "questions": questions,
                })

                # Wait for user's follow-up answer
                followup = await websocket.receive_json()
                user_input = followup.get("user_input", "")
                # Generate a new thread_id so the pipeline restarts cleanly
                session_id = uuid.uuid4().hex[:12]
                continue

            # ── Pipeline completed normally ──────────────────────────────
            design_output = final.get("design_output", {})
            if design_output:
                write_generated_files(design_output, session_id)
                save_session(design_output, user_input, session_id)
            validation_errors = final.get("validation_errors", [])

            await websocket.send_json({
                "type": "complete",
                "session_id": session_id,
                "design": design_output,
                "validation_errors": validation_errors,
            })

            logger.info("ws_session_done", session=session_id)
            break

    except WebSocketDisconnect:
        logger.info("ws_client_disconnected")
    except Exception as exc:
        logger.error("ws_error", error=str(exc), exc_info=True)
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass
