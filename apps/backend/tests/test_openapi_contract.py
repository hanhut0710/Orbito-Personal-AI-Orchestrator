"""Verify the generated FastAPI OpenAPI schema covers all Phase 2 modules cleanly."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from orbito.main import create_app
from orbito.shared.config import Settings
from orbito.shared.secrets import InMemorySecretStore


def test_openapi_schema_exposes_all_phase2_modules(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, auth_token=None, dev_mode=True)
    app = create_app(
        settings,
        shutdown_callback=lambda: None,
        secret_store=InMemorySecretStore(),
    )

    with TestClient(app) as client:
        resp = client.get("/openapi.json")
        assert resp.status_code == 200
        schema = resp.json()

    app.state.engine.dispose()

    assert schema["openapi"].startswith("3.")
    paths = set(schema["paths"].keys())
    required_paths = {
        "/api/v1/health",
        "/internal/shutdown",
        "/api/v1/preferences",
        "/api/v1/preferences/llm-api-key",
        "/api/v1/agent/llm/health",
        "/api/v1/goals",
        "/api/v1/projects",
        "/api/v1/milestones",
        "/api/v1/tasks",
        "/api/v1/tasks/{task_id}/archive",
        "/api/v1/tasks/{task_id}/dependencies",
        "/api/v1/conversations",
        "/api/v1/conversations/summaries",
        "/api/v1/conversations/{conversation_id}/summary",
        "/api/v1/conversations/{conversation_id}/messages",
        "/api/v1/memories",
        "/api/v1/memories/proposals",
        "/api/v1/memories/search",
        "/api/v1/memories/{memory_id}/approve",
        "/api/v1/memories/{memory_id}/reject",
        "/api/v1/audit/user-actions",
        "/api/v1/audit/agent-actions",
        "/api/v1/audit/user-actions/{log_id}/undo",
        "/api/v1/audit/user-batches/{batch_id}/undo",
        "/api/v1/audit/agent-actions/{log_id}/undo",
        "/api/v1/audit/agent-proposal-groups/{proposal_group_id}/undo",
    }
    missing = required_paths - paths
    assert missing == set(), f"Missing OpenAPI paths: {sorted(missing)}"
    assert "/api/v1/agent/ollama/health" not in paths
