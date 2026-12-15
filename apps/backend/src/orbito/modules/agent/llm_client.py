"""Async HTTP adapter for the Google Gemini REST API (BYOK, ADR-0005).

Security invariants:
- Transmit the Gemini API key strictly in the `x-goog-api-key` HTTP header (never `?key=...`).
- Scrub any accidental key occurrence from error messages before returning or raising.
"""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from orbito.modules.agent.schemas import LLMHealthResponse
from orbito.shared.errors import OrbitoError
from orbito.shared.secrets import scrub_secret


class LLMUnavailableError(OrbitoError):
    """Raised when the configured LLM provider is unavailable, misconfigured, or rate-limited."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "llm_unavailable",
        status_code: int = 503,
    ) -> None:
        super().__init__(message, code=code, status_code=status_code)


class LLMClientProtocol(Protocol):
    """Abstract LLM interface allowing deterministic test doubles in automated tests."""

    async def check_health(
        self,
        *,
        base_url: str,
        configured_model: str,
        api_key: str | None,
    ) -> LLMHealthResponse: ...

    async def chat_json(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None,
        system_prompt: str,
        user_prompt: str,
    ) -> str: ...


def _normalize_model_id(model: str) -> str:
    return model.strip().removeprefix("models/")


def _extract_generate_content_models(payload: Any) -> list[str]:
    """Extract normalized model IDs that support `generateContent` from Gemini `/models`."""
    if not isinstance(payload, dict):
        return []
    raw_models = payload.get("models")
    if not isinstance(raw_models, list):
        return []

    names: list[str] = []
    for entry in raw_models:
        if not isinstance(entry, dict):
            continue
        raw_name = entry.get("name")
        methods = entry.get("supportedGenerationMethods")
        if (
            isinstance(raw_name, str)
            and isinstance(methods, list)
            and "generateContent" in methods
        ):
            normalized = _normalize_model_id(raw_name)
            if normalized and normalized not in names:
                names.append(normalized)
    return names


def _extract_gemini_error_detail(resp: httpx.Response, api_key: str | None) -> str:
    """Safely extract Google API error details while scrubbing any secret string."""
    detail = f"HTTP {resp.status_code}"
    try:
        data: Any = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                msg = err.get("message")
                if isinstance(msg, str) and msg.strip():
                    detail = msg.strip()
    except Exception:
        pass
    return scrub_secret(detail, api_key)


def _is_auth_error(resp: httpx.Response, detail: str) -> bool:
    if resp.status_code in (401, 403):
        return True
    lower = detail.lower()
    return resp.status_code == 400 and ("api key" in lower or "api_key_invalid" in lower)


class GeminiHttpClient:
    """Thin httpx client calling Google Gemini REST API with native JSON mode (ADR-0005)."""

    def __init__(
        self,
        *,
        health_timeout: float = 8.0,
        chat_timeout: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._health_timeout = health_timeout
        self._chat_timeout = chat_timeout
        self._transport = transport

    def _build_client(self, timeout: float) -> httpx.AsyncClient:
        if self._transport is not None:
            return httpx.AsyncClient(timeout=timeout, transport=self._transport)
        return httpx.AsyncClient(timeout=timeout)

    async def check_health(
        self,
        *,
        base_url: str,
        configured_model: str,
        api_key: str | None,
    ) -> LLMHealthResponse:
        clean_url = base_url.rstrip("/")
        if not api_key or not api_key.strip():
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=clean_url,
                configured_model=configured_model,
                api_key_configured=False,
                model_available=False,
                error="Gemini API key is not configured. Add your API key in Preferences.",
            )

        clean_key = api_key.strip()
        model_id = _normalize_model_id(configured_model)
        headers = {"x-goog-api-key": clean_key}

        try:
            async with self._build_client(self._health_timeout) as client:
                list_resp = await client.get(
                    f"{clean_url}/models",
                    params={"pageSize": "100"},
                    headers=headers,
                )
                if list_resp.status_code == 200:
                    available_models = _extract_generate_content_models(list_resp.json())
                    if model_id in available_models:
                        return LLMHealthResponse(
                            online=True,
                            provider="gemini",
                            base_url=clean_url,
                            configured_model=configured_model,
                            api_key_configured=True,
                            model_available=True,
                            available_models=available_models,
                            error=None,
                        )
                    # Model not in page 1 list: verify directly via GET /models/{model_id}.
                    direct_resp = await client.get(
                        f"{clean_url}/models/{model_id}",
                        headers=headers,
                    )
                    if direct_resp.status_code == 200:
                        merged = (
                            available_models
                            if model_id in available_models
                            else [model_id, *available_models]
                        )
                        return LLMHealthResponse(
                            online=True,
                            provider="gemini",
                            base_url=clean_url,
                            configured_model=configured_model,
                            api_key_configured=True,
                            model_available=True,
                            available_models=merged,
                            error=None,
                        )
                    direct_detail = _extract_gemini_error_detail(direct_resp, clean_key)
                    if direct_resp.status_code == 404:
                        return LLMHealthResponse(
                            online=False,
                            provider="gemini",
                            base_url=clean_url,
                            configured_model=configured_model,
                            api_key_configured=True,
                            model_available=False,
                            available_models=available_models,
                            error=(
                                f"Model '{configured_model}' was not found on Google Gemini API "
                                f"(HTTP 404: {direct_detail}). Choose an available model below."
                            ),
                        )
                    resp = direct_resp
                else:
                    available_models = []
                    resp = list_resp
        except httpx.TimeoutException:
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=clean_url,
                configured_model=configured_model,
                api_key_configured=True,
                model_available=False,
                available_models=[],
                error=(
                    f"Connection to Google Gemini API timed out after {self._health_timeout:.0f}s."
                ),
            )
        except httpx.HTTPError as exc:
            safe_exc = scrub_secret(str(exc), clean_key)
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=clean_url,
                configured_model=configured_model,
                api_key_configured=True,
                model_available=False,
                available_models=[],
                error=f"Cannot reach Google Gemini API (network offline or error): {safe_exc}",
            )

        detail = _extract_gemini_error_detail(resp, clean_key)
        if _is_auth_error(resp, detail):
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=clean_url,
                configured_model=configured_model,
                api_key_configured=True,
                model_available=False,
                available_models=available_models,
                error=(
                    f"Invalid or unauthorized Gemini API key (HTTP {resp.status_code}: {detail}). "
                    "Please verify your key in Preferences."
                ),
            )
        if resp.status_code == 404:
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=clean_url,
                configured_model=configured_model,
                api_key_configured=True,
                model_available=False,
                available_models=available_models,
                error=(
                    f"Gemini endpoint or model '{configured_model}' was not found "
                    f"(HTTP 404: {detail}). Check Base URL and model name in Preferences."
                ),
            )
        if resp.status_code == 429:
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=clean_url,
                configured_model=configured_model,
                api_key_configured=True,
                model_available=True,
                available_models=available_models,
                error="Google Gemini API rate limit or quota exceeded (HTTP 429). Retry shortly.",
            )
        return LLMHealthResponse(
            online=False,
            provider="gemini",
            base_url=clean_url,
            configured_model=configured_model,
            api_key_configured=True,
            model_available=False,
            available_models=available_models,
            error=f"Google Gemini API error (HTTP {resp.status_code}): {detail}",
        )

    async def chat_json(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        if not api_key or not api_key.strip():
            raise LLMUnavailableError(
                "Gemini API key is not configured. Add your API key in Preferences.",
                code="llm_not_configured",
                status_code=503,
            )

        clean_key = api_key.strip()
        clean_url = base_url.rstrip("/")
        model_id = _normalize_model_id(model)
        url = f"{clean_url}/models/{model_id}:generateContent"
        headers = {
            "x-goog-api-key": clean_key,
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
            },
        }

        try:
            async with self._build_client(self._chat_timeout) as client:
                resp = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise LLMUnavailableError(
                f"Google Gemini API timed out after {self._chat_timeout:.0f}s for model '{model}'.",
                code="llm_timeout",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            safe_exc = scrub_secret(str(exc), clean_key)
            raise LLMUnavailableError(
                f"Network error contacting Google Gemini API: {safe_exc}",
                code="llm_network_error",
                status_code=503,
            ) from exc

        if resp.status_code >= 400:
            detail = _extract_gemini_error_detail(resp, clean_key)
            if _is_auth_error(resp, detail):
                raise LLMUnavailableError(
                    "Invalid or unauthorized Gemini API key. Please check your key in Preferences.",
                    code="llm_auth_error",
                    status_code=401,
                )
            if resp.status_code == 429:
                raise LLMUnavailableError(
                    "Google Gemini API rate limit or quota exceeded (HTTP 429). "
                    "Please wait a moment and retry.",
                    code="llm_rate_limited",
                    status_code=429,
                )
            if resp.status_code == 404:
                raise LLMUnavailableError(
                    f"Gemini model '{model}' was not found (HTTP 404: {detail}). "
                    "Check your model name and Base URL in Preferences.",
                    code="llm_model_not_found",
                    status_code=404,
                )
            raise LLMUnavailableError(
                f"Google Gemini API request failed (HTTP {resp.status_code}): {detail}",
                code="llm_unavailable",
                status_code=503,
            )

        try:
            payload: dict[str, Any] = resp.json()
        except ValueError as exc:
            raise LLMUnavailableError(
                "Google Gemini API returned a non-JSON HTTP response.",
                code="llm_invalid_response",
                status_code=502,
            ) from exc

        candidates = payload.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            feedback = payload.get("promptFeedback")
            reason = (
                feedback.get("blockReason")
                if isinstance(feedback, dict) and feedback.get("blockReason")
                else "no candidates returned"
            )
            raise LLMUnavailableError(
                f"Google Gemini API returned no response ({reason}).",
                code="llm_empty_response",
                status_code=502,
            )

        first = candidates[0]
        content = first.get("content") if isinstance(first, dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            raise LLMUnavailableError(
                "Google Gemini API returned an unexpected candidate payload.",
                code="llm_invalid_response",
                status_code=502,
            )

        # Gemini 2.5 models may include internal thought parts (`thought: true`); exclude them
        # so structured JSON parsing reads only the final model response text.
        text_chunks = [
            str(part["text"])
            for part in parts
            if isinstance(part, dict)
            and isinstance(part.get("text"), str)
            and not part.get("thought", False)
        ]
        if not text_chunks:
            raise LLMUnavailableError(
                "Google Gemini API candidate did not contain any text content.",
                code="llm_empty_response",
                status_code=502,
            )
        return "".join(text_chunks)
