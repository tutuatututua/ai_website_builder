from __future__ import annotations

import structlog
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from app.models.request import DesignRequest
from app.models.response import DesignResponse
from app.services.design_service import DesignService

router = APIRouter()
logger = structlog.get_logger()

_service = DesignService()


@router.post("/design", response_model=DesignResponse)
async def create_design(request: DesignRequest) -> DesignResponse:
    """Accept user requirements and return a structured system design.

    Supports both initial generation and incremental updates when
    ``existing_design`` is provided.
    """
    try:
        result = await _service.generate_design(
            user_input=request.user_input,
            existing_design=request.existing_design,
        )
        return DesignResponse(success=True, design=result)
    except Exception as exc:
        logger.error("design_endpoint_error", error=str(exc), exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/design/schema")
async def design_schema() -> dict:
    """Return the JSON schema of the design output for documentation."""
    from app.models.design import DesignOutput

    return DesignOutput.model_json_schema()


@router.get("/design/graph")
async def design_graph(format: str = "mermaid"):
    """Return the pipeline graph visualization.

    Query params:
      - format=mermaid  (default) — returns Mermaid text
      - format=png      — returns PNG image
    """
    from pipeline.graph import build_graph

    graph = build_graph().compile()
    drawable = graph.get_graph()

    if format == "png":
        try:
            png_bytes = drawable.draw_mermaid_png()
        except Exception as exc:
            logger.error("graph_png_error", error=str(exc))
            raise HTTPException(
                status_code=500,
                detail=f"PNG generation failed: {exc}. Try format=mermaid instead.",
            )
        return Response(content=png_bytes, media_type="image/png")

    return {"mermaid": drawable.draw_mermaid()}
