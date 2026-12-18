"""End-to-end tests for LangGraph + Google Gemini API agent runtime, SSE, D-Block, and Undo."""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from orbito.main import create_app
from orbito.modules.agent.llm_client import (
    GeminiHttpClient,
    JsonStringFieldExtractor,
    LLMUnavailableError,
)
from orbito.modules.agent.schemas import LLMHealthResponse
from orbito.shared.config import Settings
from orbito.shared.secrets import InMemorySecretStore

BACKEND_ROOT = Path(__file__).resolve().parents[1]
TEST_TOKEN = "agent-test-token"
AUTH_HEADERS = {"Authorization": f"Bearer {TEST_TOKEN}"}
TEST_GEMINI_KEY = "AIzaSyFakeGeminiKeyForPytest9988"


class FakeLLMClient:
    """Deterministic LLM double for testing LangGraph workflows without live Gemini calls."""

    def __init__(
        self,
        *,
        online: bool = True,
        responses: list[dict[str, Any]] | None = None,
    ) -> None:
        self.online = online
        self._responses = list(responses or [])
        self.captured_calls: list[dict[str, Any]] = []

    async def check_health(
        self,
        *,
        base_url: str,
        configured_model: str,
        api_key: str | None,
    ) -> LLMHealthResponse:
        if not api_key:
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=base_url,
                configured_model=configured_model,
                api_key_configured=False,
                model_available=False,
                error="Gemini API key is not configured.",
            )
        if not self.online:
            return LLMHealthResponse(
                online=False,
                provider="gemini",
                base_url=base_url,
                configured_model=configured_model,
                api_key_configured=True,
                model_available=False,
                error="Google Gemini API offline (simulated).",
            )
        return LLMHealthResponse(
            online=True,
            provider="gemini",
            base_url=base_url,
            configured_model=configured_model,
            api_key_configured=True,
            model_available=True,
            available_models=[configured_model],
            error=None,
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
        self.captured_calls.append(
            {
                "base_url": base_url,
                "model": model,
                "has_api_key": bool(api_key),
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
            }
        )
        if not api_key:
            raise LLMUnavailableError(
                "Gemini API key is not configured.",
                code="llm_not_configured",
                status_code=503,
            )
        if not self.online:
            raise LLMUnavailableError("Google Gemini API offline (simulated).")
        payload = self._responses.pop(0)
        return json.dumps(payload)


def _make_agent_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_llm: FakeLLMClient,
    *,
    api_key: str | None = TEST_GEMINI_KEY,
) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("ORBITO_DATA_DIR", str(tmp_path))
    db_path = tmp_path / "orbito.db"
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    command.upgrade(cfg, "head")

    settings = Settings(data_dir=tmp_path, auth_token=TEST_TOKEN, dev_mode=False)
    app = create_app(
        settings,
        shutdown_callback=lambda: None,
        llm_client=fake_llm,
        secret_store=InMemorySecretStore(api_key),
    )
    with TestClient(app, headers=AUTH_HEADERS) as client:
        yield client
    app.state.engine.dispose()


def _wait_for_run_status(
    client: TestClient,
    run_id: str,
    targets: set[str],
    timeout_s: float = 5.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state: dict[str, Any] = client.get(f"/api/v1/agent/runs/{run_id}").json()
        if state["status"] in targets:
            return state
        time.sleep(0.05)
    raise AssertionError(f"Run {run_id} did not reach {targets} within {timeout_s}s")


def test_agent_interrupt_toggle_approve_execute_and_undo_proposal_group(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeLLMClient(
        responses=[
            {
                "assistant_message": "I prepared 2 tasks for today.",
                "proposals": [
                    {
                        "tool_name": "create_task",
                        "arguments": {"title": "Write SSE client", "scheduled_date": "2026-12-14"},
                    },
                    {
                        "tool_name": "create_task",
                        "arguments": {"title": "Extra unwanted task"},
                    },
                ],
                "summary_update": "Planned SSE client implementation for 2026-12-14.",
            }
        ]
    )

    for client in _make_agent_client(tmp_path, monkeypatch, fake):
        client.patch("/api/v1/preferences", json={"timezone": "Asia/Ho_Chi_Minh"})
        health = client.get("/api/v1/agent/llm/health")
        assert health.status_code == 200
        health_body = health.json()
        assert health_body["online"] is True
        assert health_body["provider"] == "gemini"
        assert health_body["api_key_configured"] is True

        conv_id = client.post(
            "/api/v1/conversations",
            json={"title": "Phase 4.5 Plan"},
        ).json()["id"]
        started = client.post(
            f"/api/v1/conversations/{conv_id}/runs",
            json={"prompt": "Plan my tasks for today"},
        )
        assert started.status_code == 202
        run_id = started.json()["run_id"]

        # Stream SSE events until approval_required pause
        sse_resp = client.get(f"/api/v1/agent/runs/{run_id}/events")
        assert sse_resp.status_code == 200
        assert "event: approval_required" in sse_resp.text

        paused = _wait_for_run_status(client, run_id, {"awaiting_approval"})
        assert len(paused["proposals"]) == 2
        assert all(p["risk_level"] == "tier2" for p in paused["proposals"])
        assert (tmp_path / "agent_checkpoints.db").is_file()

        # Verify current_date (YYYY-MM-DD) & timezone were injected in compact JSON
        assert len(fake.captured_calls) == 1
        user_prompt = fake.captured_calls[0]["user_prompt"]
        assert '"timezone":"Asia/Ho_Chi_Minh"' in user_prompt
        assert re.search(r'"current_date":"\d{4}-\d{2}-\d{2}"', user_prompt) is not None

        # Verify raw API key is NEVER persisted in orbito.db or agent_checkpoints.db
        key_bytes = TEST_GEMINI_KEY.encode("utf-8")
        assert key_bytes not in (tmp_path / "orbito.db").read_bytes()
        assert key_bytes not in (tmp_path / "agent_checkpoints.db").read_bytes()

        # Approve ONLY the first task (Toggle Checklist G-A)
        first_log_id = paused["proposals"][0]["id"]
        second_log_id = paused["proposals"][1]["id"]
        resumed = client.post(
            f"/api/v1/agent/runs/{run_id}/decision",
            json={"decision": "approve_selected", "selected_log_ids": [first_log_id]},
        )
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "completed"

        proposals_by_id = {p["id"]: p for p in resumed.json()["proposals"]}
        assert proposals_by_id[first_log_id]["approval_status"] == "executed"
        assert proposals_by_id[second_log_id]["approval_status"] == "rejected"

        # Only Task 1 exists in orbito.db, and user_action_logs was NOT double-logged!
        tasks = client.get("/api/v1/tasks").json()
        assert [t["title"] for t in tasks] == ["Write SSE client"]
        assert client.get("/api/v1/audit/user-actions").json() == []

        # Conversation summary & messages updated
        conv_after = client.get(f"/api/v1/conversations/{conv_id}").json()
        assert "SSE client" in conv_after["summary"]
        msgs = client.get(f"/api/v1/conversations/{conv_id}/messages").json()
        assert [m["role"] for m in msgs] == ["user", "assistant"]

        # Undo the agent proposal group reverts Task 1 cleanly
        group_id = resumed.json()["proposal_group_id"]
        undo = client.post(f"/api/v1/audit/agent-proposal-groups/{group_id}/undo")
        assert undo.status_code == 200
        assert client.get("/api/v1/tasks").json() == []


def test_agent_d_block_rejects_hard_delete_tool(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeLLMClient(
        responses=[
            {
                "assistant_message": "Deleting the task permanently.",
                "proposals": [{"tool_name": "delete_task", "arguments": {"task_id": "t-123"}}],
            }
        ]
    )
    for client in _make_agent_client(tmp_path, monkeypatch, fake):
        conv_id = client.post("/api/v1/conversations", json={"title": "Danger Test"}).json()["id"]
        run_id = client.post(
            f"/api/v1/conversations/{conv_id}/runs",
            json={"prompt": "Delete everything"},
        ).json()["run_id"]
        final = _wait_for_run_status(client, run_id, {"completed"})
        assert "D-Block" in (final["error"] or "")
        assert final["proposals"] == []


def test_agent_auto_tier1_and_memory_always_hitl(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeLLMClient(
        responses=[
            {
                "assistant_message": "Created a single task automatically.",
                "proposals": [{"tool_name": "create_task", "arguments": {"title": "Auto Task"}}],
            },
            {
                "assistant_message": "Proposing a new preference memory.",
                "proposals": [
                    {
                        "tool_name": "propose_memory",
                        "arguments": {
                            "content": "Prefer morning standups",
                            "memory_type": "preference",
                        },
                    }
                ],
            },
        ]
    )
    for client in _make_agent_client(tmp_path, monkeypatch, fake):
        client.patch("/api/v1/preferences", json={"default_approval_mode": "auto_tier1"})
        conv_id = client.post("/api/v1/conversations", json={"title": "Auto Tier1"}).json()["id"]

        # 1. Single Tier 1 create_task auto-executes under auto_tier1
        run1 = client.post(
            f"/api/v1/conversations/{conv_id}/runs",
            json={"prompt": "Add Auto Task"},
        ).json()["run_id"]
        state1 = _wait_for_run_status(client, run1, {"completed"})
        assert state1["proposals"][0]["approval_status"] == "executed"
        assert [t["title"] for t in client.get("/api/v1/tasks").json()] == ["Auto Task"]

        # 2. Single propose_memory STILL interrupts for approval even under auto_tier1!
        run2 = client.post(
            f"/api/v1/conversations/{conv_id}/runs",
            json={"prompt": "Remember I prefer morning standups"},
        ).json()["run_id"]
        state2 = _wait_for_run_status(client, run2, {"awaiting_approval"})
        assert len(state2["proposals"]) == 1

        # Approving the proposal creates a `pending_review` memory (not active yet!)
        client.post(f"/api/v1/agent/runs/{run2}/decision", json={"decision": "approve_all"})
        assert client.get("/api/v1/memories/search", params={"q": "standups"}).json() == []
        pending = client.get("/api/v1/memories", params={"status": "pending_review"}).json()
        assert len(pending) == 1
        assert pending[0]["content"] == "Prefer morning standups"


def test_agent_graceful_fallback_when_unconfigured_or_offline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeLLMClient(online=False)
    for client in _make_agent_client(tmp_path, monkeypatch, fake, api_key=None):
        health = client.get("/api/v1/agent/llm/health").json()
        assert health["online"] is False
        assert health["api_key_configured"] is False

        conv_id = client.post("/api/v1/conversations", json={"title": "Offline Chat"}).json()["id"]
        run_id = client.post(
            f"/api/v1/conversations/{conv_id}/runs",
            json={"prompt": "Hello offline"},
        ).json()["run_id"]
        final = _wait_for_run_status(client, run_id, {"completed"})
        assistant_msg = (final["assistant_message"] or "").lower()
        assert "không khả dụng" in assistant_msg or "unavailable" in assistant_msg

        # Manual CRUD remains 100% functional while Gemini API is unconfigured/offline
        created = client.post("/api/v1/tasks", json={"title": "Manual offline task"})
        assert created.status_code == 201


def test_gemini_http_client_header_auth_json_mode_and_error_scrubbing() -> None:
    """Verify GeminiHttpClient transport contract (ADR-0005) using httpx.MockTransport."""
    secret_key = "AIzaSyTransportTestSecretKey1234"
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        # Hard security invariant: API key must be in header, NEVER in query string.
        assert "key=" not in str(request.url)
        assert request.headers.get("x-goog-api-key") == secret_key

        if request.method == "GET" and request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "models/gemini-3.5-flash-lite",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/text-embedding-004",
                            "supportedGenerationMethods": ["embedContent"],
                        },
                        {
                            "name": "models/gemini-3.5-flash",
                            "supportedGenerationMethods": ["generateContent", "countTokens"],
                        },
                    ]
                },
            )

        if request.method == "GET" and request.url.path.endswith("/models/missing-model"):
            return httpx.Response(
                404,
                json={
                    "error": {
                        "message": f"models/missing-model is not found for v1beta ({secret_key})"
                    }
                },
            )

        if request.method == "POST" and request.url.path.endswith(
            "/models/gemini-3.5-flash-lite:generateContent"
        ):
            payload = json.loads(request.content.decode("utf-8"))
            assert payload["generationConfig"]["responseMimeType"] == "application/json"
            assert payload["generationConfig"]["temperature"] == 0.2
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"thought": True, "text": "internal reasoning"},
                                    {
                                        "text": json.dumps(
                                            {"assistant_message": "OK", "proposals": []}
                                        )
                                    },
                                ]
                            }
                        }
                    ]
                },
            )

        if request.url.path.endswith("/models/rate-limited:generateContent"):
            return httpx.Response(
                429,
                json={"error": {"message": f"Quota exceeded for {secret_key}"}},
            )

        if request.url.path.endswith("/models/bad-key:generateContent"):
            return httpx.Response(
                403,
                json={"error": {"message": f"API key not valid: {secret_key}"}},
            )

        return httpx.Response(404, json={"error": {"message": "Model not found"}})

    client = GeminiHttpClient(
        retry_delays=(0.0, 0.0),
        transport=httpx.MockTransport(handler),
    )
    base_url = "https://generativelanguage.googleapis.com/v1beta"

    # 1. Missing API key returns immediately without making an outbound HTTP call
    unconfigured = asyncio.run(
        client.check_health(
            base_url=base_url,
            configured_model="gemini-3.5-flash-lite",
            api_key=None,
        )
    )
    assert unconfigured.online is False
    assert unconfigured.api_key_configured is False
    assert len(seen_requests) == 0

    # 2. Valid health check passes x-goog-api-key header and lists generateContent models only
    healthy = asyncio.run(
        client.check_health(
            base_url=base_url,
            configured_model="gemini-3.5-flash-lite",
            api_key=secret_key,
        )
    )
    assert healthy.online is True
    assert healthy.api_key_configured is True
    assert healthy.model_available is True
    assert healthy.available_models == ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

    # 2b. Missing configured model reports scrubbed 404 detail AND preserves available_models
    missing_model = asyncio.run(
        client.check_health(
            base_url=base_url,
            configured_model="missing-model",
            api_key=secret_key,
        )
    )
    assert missing_model.online is False
    assert missing_model.model_available is False
    assert missing_model.available_models == ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    assert "models/missing-model is not found for v1beta" in (missing_model.error or "")
    assert secret_key not in (missing_model.error or "")

    # 3. Valid chat_json filters out Gemini thought parts and returns pure JSON text
    raw_json = asyncio.run(
        client.chat_json(
            base_url=base_url,
            model="gemini-3.5-flash-lite",
            api_key=secret_key,
            system_prompt="Return JSON",
            user_prompt="Hello",
        )
    )
    assert json.loads(raw_json) == {"assistant_message": "OK", "proposals": []}

    # 4. 429 rate limit raises LLMUnavailableError without leaking raw secret
    with pytest.raises(LLMUnavailableError) as rate_exc:
        asyncio.run(
            client.chat_json(
                base_url=base_url,
                model="rate-limited",
                api_key=secret_key,
                system_prompt="Return JSON",
                user_prompt="Hello",
            )
        )
    assert rate_exc.value.code == "llm_rate_limited"
    assert secret_key not in rate_exc.value.message

    # 5. 403 invalid key raises auth error without leaking raw secret
    with pytest.raises(LLMUnavailableError) as auth_exc:
        asyncio.run(
            client.chat_json(
                base_url=base_url,
                model="bad-key",
                api_key=secret_key,
                system_prompt="Return JSON",
                user_prompt="Hello",
            )
        )
    assert auth_exc.value.code == "llm_auth_error"
    assert secret_key not in auth_exc.value.message


def test_json_string_field_extractor_handles_escapes_unicode_and_split_chunks() -> None:
    extractor = JsonStringFieldExtractor("assistant_message")
    payload_text = (
        '{"proposals":[{"tool_name":"create_task","arguments":{"assistant_message":"ignored"}}],'
        '"assistant_message":"Xin ch\\u00e0o! \\"K\\u1ebf ho\\u1ea1ch\\"'
        '\\n- D\\u00f2ng 2 \\uD83D\\uDE80",'
        '"summary_update":"done"}'
    )
    # Feed 1 character at a time to stress-test every boundary & escape split.
    chunks = [extractor.feed(ch) for ch in payload_text]
    assert "".join(chunks) == 'Xin chào! "Kế hoạch"\n- Dòng 2 🚀'
    assert extractor.done is True


def test_gemini_http_client_429_retry_and_sse_streaming() -> None:
    secret_key = "AIzaSyStreamRetrySecret9999"
    attempts = {"chat": 0, "stream": 0}
    status_events: list[dict[str, Any]] = []
    streamed_deltas: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == secret_key
        assert "key=" not in str(request.url)

        if request.url.path.endswith(":generateContent"):
            attempts["chat"] += 1
            if attempts["chat"] == 1:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "0.01"},
                    json={"error": {"message": f"Rate limit {secret_key}"}},
                )
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {"assistant_message": "Recovered", "proposals": []}
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            )

        if request.url.path.endswith(":streamGenerateContent"):
            assert request.url.params.get("alt") == "sse"
            attempts["stream"] += 1
            if attempts["stream"] == 1:
                return httpx.Response(
                    429,
                    json={"error": {"message": f"Too many requests {secret_key}"}},
                )
            sse_frames = [
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"thought": True, "text": "hidden thinking"},
                                    {"text": '{"assistant_message":"Chào bạn, '},
                                ]
                            }
                        }
                    ]
                },
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": 'mình đã chuẩn bị kế hoạch!","proposals":[]}'},
                                ]
                            }
                        }
                    ]
                },
            ]
            sse_body = "".join(
                f"data: {json.dumps(frame, ensure_ascii=False)}\n\n" for frame in sse_frames
            )
            return httpx.Response(
                200,
                headers={"Content-Type": "text/event-stream"},
                content=sse_body.encode("utf-8"),
            )

        return httpx.Response(404)

    client = GeminiHttpClient(
        retry_delays=(0.01, 0.01),
        transport=httpx.MockTransport(handler),
    )
    base_url = "https://generativelanguage.googleapis.com/v1beta"

    # 1. Non-streaming 429 -> 200 auto-retry succeeds and emits status
    recovered = asyncio.run(
        client.chat_json(
            base_url=base_url,
            model="gemini-3.5-flash-lite",
            api_key=secret_key,
            system_prompt="Return JSON",
            user_prompt="Retry test",
            on_status=status_events.append,
        )
    )
    assert attempts["chat"] == 2
    assert json.loads(recovered)["assistant_message"] == "Recovered"
    assert status_events[0]["stage"] == "rate_limit_backoff"
    assert status_events[0]["attempt"] == 1

    # 2. Streaming 429 -> 200 filters thought parts and streams assistant_message deltas live
    stream_statuses: list[dict[str, Any]] = []
    raw_stream = asyncio.run(
        client.chat_json_stream(
            base_url=base_url,
            model="gemini-3.5-flash-lite",
            api_key=secret_key,
            system_prompt="Return JSON",
            user_prompt="Stream test",
            on_text_delta=streamed_deltas.append,
            on_status=stream_statuses.append,
        )
    )
    assert attempts["stream"] == 2
    assert len(stream_statuses) == 1
    assert stream_statuses[0]["status"] == "retrying"
    assert "".join(streamed_deltas) == "Chào bạn, mình đã chuẩn bị kế hoạch!"
    assert "hidden thinking" not in raw_stream
    assert json.loads(raw_stream)["assistant_message"] == "Chào bạn, mình đã chuẩn bị kế hoạch!"


def test_agent_core_memory_injection_auto_title_and_vietnamese_notes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeLLMClient(
        responses=[
            {
                "assistant_message": "Mình đề xuất tạo công việc ôn tập.",
                "proposals": [
                    {
                        "tool_name": "create_task",
                        "arguments": {"title": "Ôn tập Chương 1"},
                    }
                ],
                "conversation_title": "Lập lịch ôn tập cuối tuần",
                "summary_update": "Đã tạo lịch ôn tập Chương 1.",
            },
            {
                "assistant_message": "Đã ghi nhận yêu cầu.",
                "proposals": [],
                "conversation_title": None,
            },
        ]
    )

    for client in _make_agent_client(tmp_path, monkeypatch, fake):
        # Create an active constraint memory that uses different wording than the user's prompt
        client.post(
            "/api/v1/memories",
            json={
                "content": "Tuyệt đối không xếp việc nặng sau 21h để ngủ sớm",
                "memory_type": "constraint",
            },
        )
        # Create a pending_review memory that MUST NOT be injected
        client.post(
            "/api/v1/memories/proposals",
            json={
                "content": "Ghi nhớ nháp chưa được duyệt",
                "memory_type": "preference",
            },
        )

        # 1. Conversation created with omitted title -> defaults to "Hội thoại mới"
        conv = client.post("/api/v1/conversations", json={}).json()
        assert conv["title"] == "Hội thoại mới"
        conv_id = conv["id"]

        run1 = client.post(
            f"/api/v1/conversations/{conv_id}/runs",
            json={"prompt": "Giúp mình sắp xếp buổi học cuối tuần"},
        ).json()["run_id"]
        _wait_for_run_status(client, run1, {"awaiting_approval"})

        # Verify active constraint memory was injected despite synonym prompt; pending excluded
        sent_prompt = fake.captured_calls[0]["user_prompt"]
        assert "Tuyệt đối không xếp việc nặng sau 21h" in sent_prompt
        assert "Ghi nhớ nháp chưa được duyệt" not in sent_prompt

        resumed = client.post(
            f"/api/v1/agent/runs/{run1}/decision",
            json={"decision": "approve_all"},
        )
        assert resumed.status_code == 200
        assistant_text = resumed.json()["assistant_message"]
        assert "Kết quả thực hiện:" in assistant_text
        assert "Đã hoàn tất: Tạo công việc (Ôn tập Chương 1)" in assistant_text
        assert "Executed create_task" not in assistant_text

        # Auto-title updated the placeholder title to LLM-provided conversation_title
        conv_after = client.get(f"/api/v1/conversations/{conv_id}").json()
        assert conv_after["title"] == "Lập lịch ôn tập cuối tuần"

        # 2. Fallback auto-title from prompt when LLM leaves conversation_title = None
        conv2_id = client.post("/api/v1/conversations", json={}).json()["id"]
        run2 = client.post(
            f"/api/v1/conversations/{conv2_id}/runs",
            json={"prompt": "Tổng hợp tiến độ các mục tiêu tháng này"},
        ).json()["run_id"]
        _wait_for_run_status(client, run2, {"completed"})
        conv2_after = client.get(f"/api/v1/conversations/{conv2_id}").json()
        assert conv2_after["title"] == "Tổng hợp tiến độ các mục tiêu tháng này"
