from __future__ import annotations

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.config import settings
from app.routes.design import router as design_router
from app.routes.ws import router as ws_router

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer()
        if settings.debug
        else structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(0),
    cache_logger_on_first_use=True,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = structlog.get_logger()
    logger.info("app_starting", version="1.0.0", model=settings.llm_model)
    yield
    logger.info("app_shutting_down")


app = FastAPI(
    title="AI Website Design System",
    description=(
        "Automated fullstack web-application design generator. "
        "Converts natural-language requirements into a structured system "
        "design (theme, journeys, knowledge graph, frontend, backend, "
        "database, tests) with incremental diff support."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ── middleware ───────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── routes ──────────────────────────────────────────────────────────────
app.include_router(design_router, prefix="/api/v1", tags=["design"])
app.include_router(ws_router, tags=["websocket"])


@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "1.0.0"}


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    from fastapi.responses import Response

    return Response(status_code=204)


@app.get("/")
async def serve_frontend():
    return FileResponse("frontend/index.html")


@app.get("/ws/test")
async def ws_test():
    """Quick check that the WebSocket route is registered."""
    return {"ws_endpoint": "/ws/design", "status": "route_registered"}
