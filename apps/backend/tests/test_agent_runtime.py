"""End-to-end tests for LangGraph + Ollama agent runtime, SSE, D-Block, and Undo (ADR-0004)."""

from __future__ import annotations

import json
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from orbito.main import create_app
from orbito.modules.agent.ollama_client import OllamaUnavailableError
from orbito.modules.agent.schemas import OllamaHealthResponse
from orbito.shared.config import Settings

BACKEND_ROOT = Path(__file__).resolve().parents[1]
TEST_TOKEN = "agent-test-token"
AUTH_HEADERS = {"Authorization": f"Bearer {TEST_TOKEN}"}


class FakeOllamaClient:
    """Deterministic Ollama double for testing LangGraph workflows without live LLM calls."""

    def __init__(
        self,
        *,
        online: bool = True,
        responses: list[dict[str, Any]] | None = None,
    ) -> None:
        self.online = online
        self._responses = list(responses or [])

    async def check_health(
        self,
        *,
        base_url: str,
        configured_model: str,
    ) -> OllamaHealthResponse:
        if not self.online:
            return OllamaHealthResponse(
                online=False,
                base_url=base_url,
                configured_model=configured_model,
                available_models=[],
                model_available=False,
                error="Ollama offline (simulated).",
            )
        return OllamaHealthResponse(
            online=True,
            base_url=base_url,
            configured_model=configured_model,
            available_models=[configured_model],
            model_available=True,
            error=None,
        )

    async def chat_json(
        self,
        *,
        base_url: str,
        model: str,
        messages: list[dict[str, str]],
    ) -> str:
        if not self.online:
            raise OllamaUnavailableError("Ollama offline (simulated).")
        payload = self._responses.pop(0)
        return json.dumps(payload)


def _make_agent_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_ollama: FakeOllamaClient,
) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("ORBITO_DATA_DIR", str(tmp_path))
    db_path = tmp_path / "orbito.db"
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    command.upgrade(cfg, "head")

    settings = Settings(data_dir=tmp_path, auth_token=TEST_TOKEN, dev_mode=False)
    app = create_app(settings, shutdown_callback=lambda: None, ollama_client=fake_ollama)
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
    fake = FakeOllamaClient(
        responses=[
            {
                "assistant_message": "I prepared 2 tasks for today.",
                "proposals": [
                    {
                        "tool_name": "create_task",
                        "arguments": {"title": "Write SSE client", "scheduled_date": "2026-12-13"},
                    },
                    {
                        "tool_name": "create_task",
                        "arguments": {"title": "Extra unwanted task"},
                    },
                ],
                "summary_update": "Planned SSE client implementation for 2026-12-13.",
            }
        ]
    )

    for client in _make_agent_client(tmp_path, monkeypatch, fake):
        health = client.get("/api/v1/agent/ollama/health")
        assert health.status_code == 200
        assert health.json()["online"] is True

        conv_id = client.post("/api/v1/conversations", json={"title": "Phase 4 Plan"}).json()["id"]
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
    fake = FakeOllamaClient(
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
    fake = FakeOllamaClient(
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


def test_agent_graceful_fallback_when_ollama_offline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeOllamaClient(online=False)
    for client in _make_agent_client(tmp_path, monkeypatch, fake):
        health = client.get("/api/v1/agent/ollama/health").json()
        assert health["online"] is False

        conv_id = client.post("/api/v1/conversations", json={"title": "Offline Chat"}).json()["id"]
        run_id = client.post(
            f"/api/v1/conversations/{conv_id}/runs",
            json={"prompt": "Hello offline"},
        ).json()["run_id"]
        final = _wait_for_run_status(client, run_id, {"completed"})
        assert "unavailable" in (final["assistant_message"] or "").lower()

        # Manual CRUD remains 100% functional while Ollama is offline
        created = client.post("/api/v1/tasks", json={"title": "Manual offline task"})
        assert created.status_code == 201
