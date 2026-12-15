"""FastAPI application factory implementing the ADR-0003 Startup Contract."""

from __future__ import annotations

import ctypes
import os
import signal
import threading
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from orbito.modules.agent.llm_client import LLMClientProtocol
from orbito.modules.agent.router import router as agent_router
from orbito.modules.agent.runner import AgentRunManager
from orbito.modules.audit.router import router as audit_router
from orbito.modules.conversations.router import router as conversations_router
from orbito.modules.memories.router import router as memories_router
from orbito.modules.planning.router import router as planning_router
from orbito.modules.preferences.router import router as preferences_router
from orbito.shared.config import Settings, get_settings
from orbito.shared.database import create_session_factory, create_sqlite_engine
from orbito.shared.errors import OrbitoError
from orbito.shared.secrets import KeyringSecretStore, SecretStoreProtocol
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


def _is_process_alive(pid: int) -> bool:
    """Check whether a process ID is still alive on Windows or POSIX."""
    if pid <= 0:
        return False
    if os.name == "nt":
        synchronize = 0x00100000
        wait_timeout = 0x00000102
        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return True
        kernel32 = windll.kernel32
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return False
        try:
            result: int = int(kernel32.WaitForSingleObject(handle, 0))
            return result == wait_timeout
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _start_parent_watchdog(parent_pid: int, on_parent_exit: Callable[[], None]) -> None:
    """Poll parent Tauri PID in a daemon thread so backend exits cleanly if Tauri crashes."""

    def _watch() -> None:
        while True:
            time.sleep(2.0)
            if not _is_process_alive(parent_pid):
                on_parent_exit()
                return

    thread = threading.Thread(target=_watch, name="orbito-parent-watchdog", daemon=True)
    thread.start()


def create_app(
    settings: Settings | None = None,
    *,
    shutdown_callback: Callable[[], None] | None = None,
    llm_client: LLMClientProtocol | None = None,
    secret_store: SecretStoreProtocol | None = None,
) -> FastAPI:
    """Create and configure the Orbito FastAPI modular monolith application."""
    resolved_settings = settings or get_settings()
    engine = create_sqlite_engine(resolved_settings.orbito_db_path)
    session_factory = create_session_factory(engine)
    resolved_secret_store: SecretStoreProtocol = secret_store or KeyringSecretStore()
    on_shutdown = shutdown_callback or _default_shutdown_trigger
    agent_runner = AgentRunManager(
        session_factory=session_factory,
        checkpoints_db_path=resolved_settings.checkpoints_db_path,
        llm_client=llm_client,
        secret_store=resolved_secret_store,
    )

    if resolved_settings.parent_pid is not None:
        _start_parent_watchdog(resolved_settings.parent_pid, on_shutdown)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
        try:
            yield
        finally:
            await agent_runner.close()

    app = FastAPI(
        title="Orbito Backend API",
        version="0.1.0",
        docs_url="/docs" if resolved_settings.dev_mode else None,
        redoc_url="/redoc" if resolved_settings.dev_mode else None,
        openapi_url="/openapi.json" if resolved_settings.dev_mode else None,
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.secret_store = resolved_secret_store
    app.state.agent_runner = agent_runner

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
    app.include_router(agent_router)

    return app


def run_server() -> None:
    """CLI entrypoint for launching uvicorn using ORBITO_* environment variables."""
    import uvicorn

    settings = get_settings()
    app = create_app(settings)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
