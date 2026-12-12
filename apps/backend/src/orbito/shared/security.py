"""Local IPC token authentication middleware per ADR-0003."""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from orbito.shared.config import Settings

PUBLIC_PATHS = frozenset({"/api/v1/health"})
DEV_PUBLIC_PATHS = frozenset({"/docs", "/redoc", "/openapi.json"})


def _extract_token(request: Request) -> str | None:
    """Read token from Authorization Bearer header or X-Orbito-Token header."""
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    custom_header = request.headers.get("x-orbito-token")
    if custom_header:
        return custom_header.strip()
    return None


class LocalTokenAuthMiddleware(BaseHTTPMiddleware):
    """Verify the per-launch local IPC token when configured (Managed Mode)."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self._settings = settings

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        # Always allow CORS preflight and minimal health probe.
        if request.method == "OPTIONS" or request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        if self._settings.dev_mode and request.url.path in DEV_PUBLIC_PATHS:
            return await call_next(request)

        expected = self._settings.auth_token
        if not expected:
            if self._settings.dev_mode:
                return await call_next(request)
            return JSONResponse(
                status_code=503,
                content={
                    "code": "auth_not_configured",
                    "message": "ORBITO_AUTH_TOKEN is required outside dev mode.",
                },
            )

        provided = _extract_token(request)
        if not provided or not hmac.compare_digest(provided, expected):
            return JSONResponse(
                status_code=401,
                content={
                    "code": "unauthorized",
                    "message": "Invalid or missing local session token.",
                },
            )

        return await call_next(request)
