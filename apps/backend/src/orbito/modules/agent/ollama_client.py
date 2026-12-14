"""Async HTTP adapter for the local Ollama runtime (ADR-0004)."""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from orbito.modules.agent.schemas import OllamaHealthResponse
from orbito.shared.errors import OrbitoError


class OllamaUnavailableError(OrbitoError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="ollama_unavailable", status_code=503)


class OllamaClientProtocol(Protocol):
    """Abstract interface allowing deterministic mock adapters in automated tests."""

    async def check_health(
        self,
        *,
        base_url: str,
        configured_model: str,
    ) -> OllamaHealthResponse: ...

    async def chat_json(
        self,
        *,
        base_url: str,
        model: str,
        messages: list[dict[str, str]],
    ) -> str: ...


class OllamaHttpClient:
    """Thin httpx client calling local Ollama `/api/tags` and `/api/chat` endpoints."""

    def __init__(self, *, health_timeout: float = 3.0, chat_timeout: float = 90.0) -> None:
        self._health_timeout = health_timeout
        self._chat_timeout = chat_timeout

    async def check_health(
        self,
        *,
        base_url: str,
        configured_model: str,
    ) -> OllamaHealthResponse:
        clean_url = base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=self._health_timeout) as client:
                resp = await client.get(f"{clean_url}/api/tags")
                resp.raise_for_status()
                payload: dict[str, Any] = resp.json()
        except Exception as exc:
            return OllamaHealthResponse(
                online=False,
                base_url=clean_url,
                configured_model=configured_model,
                available_models=[],
                model_available=False,
                error=f"Ollama unreachable at {clean_url}: {exc}",
            )

        raw_models = payload.get("models", [])
        names: list[str] = [
            str(m["name"]) for m in raw_models if isinstance(m, dict) and "name" in m
        ]
        model_available = any(
            name == configured_model or name.startswith(f"{configured_model}:")
            for name in names
        )
        return OllamaHealthResponse(
            online=True,
            base_url=clean_url,
            configured_model=configured_model,
            available_models=names,
            model_available=model_available,
            error=None
            if model_available
            else f"Model '{configured_model}' is not pulled in Ollama.",
        )

    async def chat_json(
        self,
        *,
        base_url: str,
        model: str,
        messages: list[dict[str, str]],
    ) -> str:
        clean_url = base_url.rstrip("/")
        body = {
            "model": model,
            "messages": messages,
            "format": "json",
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(timeout=self._chat_timeout) as client:
                resp = await client.post(f"{clean_url}/api/chat", json=body)
                resp.raise_for_status()
                payload: dict[str, Any] = resp.json()
        except httpx.TimeoutException as exc:
            raise OllamaUnavailableError(
                f"Ollama timed out after {self._chat_timeout}s for model '{model}'."
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Failed to communicate with Ollama at {clean_url}: {exc}"
            ) from exc

        message = payload.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise OllamaUnavailableError("Ollama returned an unexpected response payload.")
        return str(message["content"])
