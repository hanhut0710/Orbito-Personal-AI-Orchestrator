"""FastAPI application factory implementing the ADR-0003 Startup Contract."""

from __future__ import annotations

import os
import signal
import threading
from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from orbito.modules.audit.router import router as audit_router
from orbito.modules.conversations.router import router as conversations_router
from orbito.modules.memories.router import router as memories_router
from orbito.modules.planning.router import router as planning_router
from orbito.modules.preferences.router import router as preferences_router
from orbito.shared.config import Settings, get_settings
from orbito.shared.database import create_session_factory, create_sqlite_engine
from orbito.shared.errors import OrbitoError
from orbito.shared.security import LocalTokenAuthMiddleware


class HealthResponse(BaseModel):
    """Minimal readiness payload exposed on GET /api/v1/health."""

    status: str
    service: str
    version: str


class ShutdownResponse(BaseModel):
    """Acknowledgement returned by POST /internal/shutdown."""

    status: str


def _default_shutdown_trigger() -> None:
    """Schedule a graceful process exit shortly after the HTTP response flushes.

    On Windows, standard POSIX SIGTERM is unreliable for console child processes,
    so Tauri calls POST /internal/shutdown with ORBITO_AUTH_TOKEN (ADR-0003).
    """

    def _exit_process() -> None:
        os.kill(os.getpid(), signal.SIGINT)

    timer = threading.Timer(0.1, _exit_process)
    timer.daemon = True
    timer.start()


def create_app(
    settings: Settings | None = None,
    *,
    shutdown_callback: Callable[[], None] | None = None,
) -> FastAPI:
    """Create and configure the Orbito FastAPI modular monolith application."""
    resolved_settings = settings or get_settings()
    engine = create_sqlite_engine(resolved_settings.orbito_db_path)
    session_factory = create_session_factory(engine)
    on_shutdown = shutdown_callback or _default_shutdown_trigger

    app = FastAPI(
        title="Orbito Backend API",
        version="0.1.0",
        docs_url="/docs" if resolved_settings.dev_mode else None,
        redoc_url="/redoc" if resolved_settings.dev_mode else None,
        openapi_url="/openapi.json" if resolved_settings.dev_mode else None,
    )

    app.state.settings = resolved_settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.effective_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(LocalTokenAuthMiddleware, settings=resolved_settings)

    @app.exception_handler(OrbitoError)
    async def handle_orbito_error(_request: Request, exc: OrbitoError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service="orbito-backend", version="0.1.0")

    @app.post("/internal/shutdown", response_model=ShutdownResponse, tags=["system"])
    def internal_shutdown() -> ShutdownResponse:
        on_shutdown()
        return ShutdownResponse(status="shutting_down")

    app.include_router(preferences_router)
    app.include_router(planning_router)
    app.include_router(conversations_router)
    app.include_router(memories_router)
    app.include_router(audit_router)

    return app


def run_server() -> None:
    """CLI entrypoint for launching uvicorn using ORBITO_* environment variables."""
    import uvicorn

    settings = get_settings()
    app = create_app(settings)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
