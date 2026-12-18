"""Async HTTP adapter for the Google Gemini REST API (BYOK, ADR-0005).

Security invariants:
- Transmit the Gemini API key strictly in the `x-goog-api-key` HTTP header (never `?key=...`).
- Scrub any accidental key occurrence from error messages before returning or raising.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

import httpx

from orbito.modules.agent.schemas import LLMHealthResponse
from orbito.shared.errors import OrbitoError
from orbito.shared.secrets import scrub_secret

StatusCallback = Callable[[dict[str, Any]], None]
TextDeltaCallback = Callable[[str], None]

_DEFAULT_RETRY_DELAYS: tuple[float, ...] = (1.5, 3.5)
_MAX_RETRY_AFTER_SECONDS = 10.0
_SIMPLE_ESCAPES: dict[str, str] = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}


class JsonStringFieldExtractor:
    """Incrementally extracts a top-level JSON string field from streaming text chunks.

    Used to stream `assistant_message` deltas to the UI in real time while Gemini
    generates a structured JSON object (`responseMimeType: application/json`).
    """

    def __init__(self, field_name: str = "assistant_message") -> None:
        self._field_name = field_name
        self._state = "SCAN"
        self._obj_depth = 0
        self._arr_depth = 0
        self._key_chars: list[str] = []
        self._in_escape = False
        self._unicode_buf: str | None = None
        self._high_surrogate: int | None = None

    @property
    def done(self) -> bool:
        return self._state == "DONE"

    def _reset_string_decoder(self) -> None:
        self._in_escape = False
        self._unicode_buf = None
        self._high_surrogate = None

    def _decode_string_char(self, ch: str) -> tuple[bool, str | None]:
        if self._unicode_buf is not None:
            self._unicode_buf += ch
            if len(self._unicode_buf) < 4:
                return False, None
            hex_text = self._unicode_buf
            self._unicode_buf = None
            try:
                code_unit = int(hex_text, 16)
            except ValueError:
                return False, f"\\u{hex_text}"
            if self._high_surrogate is not None:
                high = self._high_surrogate
                self._high_surrogate = None
                if 0xDC00 <= code_unit <= 0xDFFF:
                    cp = 0x10000 + ((high - 0xD800) << 10) + (code_unit - 0xDC00)
                    return False, chr(cp)
                return False, chr(code_unit)
            if 0xD800 <= code_unit <= 0xDBFF:
                self._high_surrogate = code_unit
                return False, None
            return False, chr(code_unit)

        if self._in_escape:
            self._in_escape = False
            if ch == "u":
                self._unicode_buf = ""
                return False, None
            self._high_surrogate = None
            return False, _SIMPLE_ESCAPES.get(ch, ch)

        if ch == "\\":
            self._in_escape = True
            return False, None
        if ch == '"':
            self._high_surrogate = None
            return True, None
        self._high_surrogate = None
        return False, ch

    def _handle_scan_char(self, ch: str) -> None:
        if ch == "{":
            self._obj_depth += 1
        elif ch == "}":
            self._obj_depth = max(0, self._obj_depth - 1)
        elif ch == "[":
            self._arr_depth += 1
        elif ch == "]":
            self._arr_depth = max(0, self._arr_depth - 1)
        elif ch == '"':
            self._reset_string_decoder()
            if self._obj_depth == 1 and self._arr_depth == 0:
                self._key_chars = []
                self._state = "KEY_STR"
            else:
                self._state = "SKIP_STR"

    def feed(self, chunk: str) -> str:
        """Consume a new JSON text chunk and return any newly decoded target characters."""
        if not chunk or self._state == "DONE":
            return ""
        emitted: list[str] = []
        for ch in chunk:
            if self._state == "DONE":
                break
            if self._state == "SCAN":
                self._handle_scan_char(ch)
            elif self._state == "SKIP_STR":
                if self._in_escape:
                    self._in_escape = False
                elif ch == "\\":
                    self._in_escape = True
                elif ch == '"':
                    self._state = "SCAN"
            elif self._state == "KEY_STR":
                closed, decoded = self._decode_string_char(ch)
                if closed:
                    if "".join(self._key_chars) == self._field_name:
                        self._state = "AFTER_KEY"
                    else:
                        self._state = "SCAN"
                elif decoded is not None:
                    self._key_chars.append(decoded)
            elif self._state == "AFTER_KEY":
                if ch.isspace():
                    continue
                if ch == ":":
                    self._state = "WAIT_VALUE"
                else:
                    self._state = "SCAN"
                    self._handle_scan_char(ch)
            elif self._state == "WAIT_VALUE":
                if ch.isspace():
                    continue
                if ch == '"':
                    self._reset_string_decoder()
                    self._state = "VALUE_STR"
                else:
                    self._state = "SCAN"
                    self._handle_scan_char(ch)
            elif self._state == "VALUE_STR":
                closed, decoded = self._decode_string_char(ch)
                if closed:
                    self._state = "DONE"
                elif decoded is not None:
                    emitted.append(decoded)
        return "".join(emitted)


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


@runtime_checkable
class StreamingLLMClientProtocol(LLMClientProtocol, Protocol):
    """Optional streaming extension implemented by GeminiHttpClient for live token deltas."""

    async def chat_json_stream(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None,
        system_prompt: str,
        user_prompt: str,
        on_text_delta: TextDeltaCallback | None = None,
        on_status: StatusCallback | None = None,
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


def _parse_retry_after_seconds(resp: httpx.Response) -> float | None:
    raw = resp.headers.get("retry-after")
    if not raw:
        return None
    try:
        seconds = float(raw.strip())
    except ValueError:
        return None
    if 0 < seconds <= _MAX_RETRY_AFTER_SECONDS:
        return seconds
    return None


def _extract_non_thought_texts(payload: dict[str, Any]) -> tuple[list[str], str | None]:
    """Extract non-thought text parts from a Gemini response or SSE chunk payload."""
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        feedback = payload.get("promptFeedback")
        reason = (
            str(feedback["blockReason"])
            if isinstance(feedback, dict) and feedback.get("blockReason")
            else None
        )
        return [], reason

    first = candidates[0]
    content = first.get("content") if isinstance(first, dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        return [], None

    texts = [
        str(part["text"])
        for part in parts
        if isinstance(part, dict)
        and isinstance(part.get("text"), str)
        and not part.get("thought", False)
    ]
    return texts, None


class GeminiHttpClient:
    """Thin httpx client calling Google Gemini REST API with native JSON mode (ADR-0005)."""

    def __init__(
        self,
        *,
        health_timeout: float = 8.0,
        chat_timeout: float = 60.0,
        retry_delays: tuple[float, ...] = _DEFAULT_RETRY_DELAYS,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._health_timeout = health_timeout
        self._chat_timeout = chat_timeout
        self._retry_delays = retry_delays
        self._transport = transport

    def _build_client(self, timeout: float) -> httpx.AsyncClient:
        if self._transport is not None:
            return httpx.AsyncClient(timeout=timeout, transport=self._transport)
        return httpx.AsyncClient(timeout=timeout)

    def _build_chat_body(self, *, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
            },
        }

    def _raise_for_error_response(
        self,
        resp: httpx.Response,
        *,
        model: str,
        clean_key: str,
        retried_rate_limit: bool,
    ) -> None:
        detail = _extract_gemini_error_detail(resp, clean_key)
        if _is_auth_error(resp, detail):
            raise LLMUnavailableError(
                "Khóa Gemini API chưa hợp lệ hoặc đã bị thu hồi. "
                "Vui lòng kiểm tra lại khóa trong mục Cài đặt.",
                code="llm_auth_error",
                status_code=401,
            )
        if resp.status_code == 429:
            suffix = " sau khi thử lại tự động" if retried_rate_limit else ""
            raise LLMUnavailableError(
                f"Google Gemini đang tạm giới hạn lượt gọi (HTTP 429){suffix}. "
                "Vui lòng đợi khoảng 10–30 giây rồi gửi lại, hoặc chọn model nhẹ hơn.",
                code="llm_rate_limited",
                status_code=429,
            )
        if resp.status_code == 404:
            raise LLMUnavailableError(
                f"Không tìm thấy model Gemini '{model}' (HTTP 404: {detail}). "
                "Vui lòng kiểm tra tên model trong mục Cài đặt.",
                code="llm_model_not_found",
                status_code=404,
            )
        raise LLMUnavailableError(
            f"Google Gemini trả về lỗi (HTTP {resp.status_code}): {detail}",
            code="llm_unavailable",
            status_code=503,
        )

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
                error="Chưa cấu hình khóa Gemini API. Hãy thêm khóa trong mục Cài đặt.",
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
                                f"Không tìm thấy model '{configured_model}' trên Google Gemini "
                                f"(HTTP 404: {direct_detail}). Hãy chọn model khả dụng bên dưới."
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
                    "Kết nối đến Google Gemini bị quá thời gian chờ "
                    f"sau {self._health_timeout:.0f} giây."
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
                error=(
                    "Không thể kết nối tới Google Gemini "
                    f"(mất mạng hoặc lỗi kết nối): {safe_exc}"
                ),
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
                    f"Khóa Gemini API chưa hợp lệ (HTTP {resp.status_code}: {detail}). "
                    "Vui lòng kiểm tra lại khóa trong mục Cài đặt."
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
                    f"Không tìm thấy địa chỉ API hoặc model '{configured_model}' "
                    f"(HTTP 404: {detail}). Kiểm tra lại trong mục Cài đặt."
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
                error=(
                    "Google Gemini đang tạm giới hạn lượt gọi (HTTP 429). "
                    "Vui lòng thử lại sau ít phút."
                ),
            )
        return LLMHealthResponse(
            online=False,
            provider="gemini",
            base_url=clean_url,
            configured_model=configured_model,
            api_key_configured=True,
            model_available=False,
            available_models=available_models,
            error=f"Google Gemini gặp lỗi (HTTP {resp.status_code}): {detail}",
        )

    async def chat_json(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None,
        system_prompt: str,
        user_prompt: str,
        on_status: StatusCallback | None = None,
    ) -> str:
        if not api_key or not api_key.strip():
            raise LLMUnavailableError(
                "Chưa cấu hình khóa Gemini API. Vui lòng thêm khóa trong mục Cài đặt.",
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
        body = self._build_chat_body(system_prompt=system_prompt, user_prompt=user_prompt)

        resp: httpx.Response | None = None
        retried_rate_limit = False
        max_attempts = len(self._retry_delays) + 1
        for attempt in range(max_attempts):
            try:
                async with self._build_client(self._chat_timeout) as client:
                    resp = await client.post(url, headers=headers, json=body)
            except httpx.TimeoutException as exc:
                raise LLMUnavailableError(
                    f"Google Gemini phản hồi quá chậm (hơn {self._chat_timeout:.0f} giây) "
                    f"với model '{model}'. Vui lòng thử lại.",
                    code="llm_timeout",
                    status_code=504,
                ) from exc
            except httpx.HTTPError as exc:
                safe_exc = scrub_secret(str(exc), clean_key)
                raise LLMUnavailableError(
                    f"Không thể kết nối tới Google Gemini (lỗi mạng): {safe_exc}",
                    code="llm_network_error",
                    status_code=503,
                ) from exc

            if resp.status_code == 429 and attempt < len(self._retry_delays):
                retried_rate_limit = True
                retry_after = _parse_retry_after_seconds(resp)
                delay = retry_after if retry_after is not None else self._retry_delays[attempt]
                if on_status is not None:
                    on_status(
                        {
                            "status": "retrying",
                            "stage": "rate_limit_backoff",
                            "attempt": attempt + 1,
                            "max_attempts": len(self._retry_delays),
                            "retry_after_seconds": delay,
                        }
                    )
                await asyncio.sleep(delay)
                continue
            break

        assert resp is not None
        if resp.status_code >= 400:
            self._raise_for_error_response(
                resp,
                model=model,
                clean_key=clean_key,
                retried_rate_limit=retried_rate_limit,
            )

        try:
            payload: dict[str, Any] = resp.json()
        except ValueError as exc:
            raise LLMUnavailableError(
                "Google Gemini trả về dữ liệu không đúng định dạng JSON.",
                code="llm_invalid_response",
                status_code=502,
            ) from exc

        text_chunks, block_reason = _extract_non_thought_texts(payload)
        if not text_chunks:
            if block_reason:
                raise LLMUnavailableError(
                    f"Google Gemini không trả về nội dung ({block_reason}).",
                    code="llm_empty_response",
                    status_code=502,
                )
            candidates = payload.get("candidates")
            if not isinstance(candidates, list) or not candidates:
                raise LLMUnavailableError(
                    "Google Gemini không trả về phản hồi nào.",
                    code="llm_empty_response",
                    status_code=502,
                )
            first = candidates[0]
            content = first.get("content") if isinstance(first, dict) else None
            parts = content.get("parts") if isinstance(content, dict) else None
            if not isinstance(parts, list):
                raise LLMUnavailableError(
                    "Google Gemini trả về cấu trúc phản hồi không hợp lệ.",
                    code="llm_invalid_response",
                    status_code=502,
                )
            raise LLMUnavailableError(
                "Google Gemini không trả về nội dung văn bản nào.",
                code="llm_empty_response",
                status_code=502,
            )
        return "".join(text_chunks)

    async def chat_json_stream(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None,
        system_prompt: str,
        user_prompt: str,
        on_text_delta: TextDeltaCallback | None = None,
        on_status: StatusCallback | None = None,
    ) -> str:
        """Stream JSON via `:streamGenerateContent?alt=sse` and emit assistant_message deltas."""
        if not api_key or not api_key.strip():
            raise LLMUnavailableError(
                "Chưa cấu hình khóa Gemini API. Vui lòng thêm khóa trong mục Cài đặt.",
                code="llm_not_configured",
                status_code=503,
            )

        clean_key = api_key.strip()
        clean_url = base_url.rstrip("/")
        model_id = _normalize_model_id(model)
        url = f"{clean_url}/models/{model_id}:streamGenerateContent"
        headers = {
            "x-goog-api-key": clean_key,
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }
        body = self._build_chat_body(system_prompt=system_prompt, user_prompt=user_prompt)

        retried_rate_limit = False
        max_attempts = len(self._retry_delays) + 1
        for attempt in range(max_attempts):
            extractor = JsonStringFieldExtractor("assistant_message")
            raw_chunks: list[str] = []
            last_block_reason: str | None = None
            should_retry_delay: float | None = None

            try:
                async with (
                    self._build_client(self._chat_timeout) as client,
                    client.stream(
                        "POST",
                        url,
                        params={"alt": "sse"},
                        headers=headers,
                        json=body,
                    ) as resp,
                ):
                    if resp.status_code == 429 and attempt < len(self._retry_delays):
                        await resp.aread()
                        retried_rate_limit = True
                        retry_after = _parse_retry_after_seconds(resp)
                        should_retry_delay = (
                            retry_after if retry_after is not None else self._retry_delays[attempt]
                        )
                    elif resp.status_code >= 400:
                        await resp.aread()
                        self._raise_for_error_response(
                            resp,
                            model=model,
                            clean_key=clean_key,
                            retried_rate_limit=retried_rate_limit,
                        )
                    else:
                        data_lines: list[str] = []

                        def _consume_sse_frame(
                            raw_data: str,
                            *,
                            chunks: list[str] = raw_chunks,
                            field_extractor: JsonStringFieldExtractor = extractor,
                        ) -> str | None:
                            cleaned_data = raw_data.strip()
                            if not cleaned_data or cleaned_data == "[DONE]":
                                return None
                            try:
                                chunk_payload: Any = json.loads(cleaned_data)
                            except ValueError:
                                return None
                            if not isinstance(chunk_payload, dict):
                                return None
                            texts, block_reason = _extract_non_thought_texts(chunk_payload)
                            for piece in texts:
                                chunks.append(piece)
                                delta = field_extractor.feed(piece)
                                if delta and on_text_delta is not None:
                                    on_text_delta(delta)
                            return block_reason

                        async for line in resp.aiter_lines():
                            if line.startswith("data:"):
                                data_lines.append(line[5:].lstrip())
                            elif line == "" and data_lines:
                                reason = _consume_sse_frame("\n".join(data_lines))
                                if reason:
                                    last_block_reason = reason
                                data_lines.clear()
                        if data_lines:
                            reason = _consume_sse_frame("\n".join(data_lines))
                            if reason:
                                last_block_reason = reason
            except httpx.TimeoutException as exc:
                raise LLMUnavailableError(
                    f"Google Gemini phản hồi quá chậm (hơn {self._chat_timeout:.0f} giây) "
                    f"với model '{model}'. Vui lòng thử lại.",
                    code="llm_timeout",
                    status_code=504,
                ) from exc
            except httpx.HTTPError as exc:
                safe_exc = scrub_secret(str(exc), clean_key)
                raise LLMUnavailableError(
                    f"Không thể kết nối tới Google Gemini (lỗi mạng): {safe_exc}",
                    code="llm_network_error",
                    status_code=503,
                ) from exc

            if should_retry_delay is not None:
                if on_status is not None:
                    on_status(
                        {
                            "status": "retrying",
                            "stage": "rate_limit_backoff",
                            "attempt": attempt + 1,
                            "max_attempts": len(self._retry_delays),
                            "retry_after_seconds": should_retry_delay,
                        }
                    )
                await asyncio.sleep(should_retry_delay)
                continue

            if not raw_chunks:
                suffix = f" ({last_block_reason})" if last_block_reason else ""
                raise LLMUnavailableError(
                    f"Google Gemini không trả về nội dung văn bản nào{suffix}.",
                    code="llm_empty_response",
                    status_code=502,
                )
            return "".join(raw_chunks)

        raise LLMUnavailableError(
            "Google Gemini đang tạm giới hạn lượt gọi (HTTP 429). Vui lòng thử lại sau.",
            code="llm_rate_limited",
            status_code=429,
        )
