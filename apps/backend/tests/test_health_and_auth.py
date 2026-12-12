"""Milestone 2.1 verification tests: health, local IPC auth, shutdown, and UUIDv7."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from orbito.main import create_app
from orbito.shared.config import Settings
from orbito.shared.ids import generate_uuid7


def test_health_is_public_and_shutdown_requires_token(tmp_path: Path) -> None:
    shutdown_called = False

    def _on_shutdown() -> None:
        nonlocal shutdown_called
        shutdown_called = True

    settings = Settings(
        data_dir=tmp_path,
        auth_token="test-secret-token-256bit",
        dev_mode=False,
    )
    app = create_app(settings, shutdown_callback=_on_shutdown)

    with TestClient(app) as client:
        health_resp = client.get("/api/v1/health")
        assert health_resp.status_code == 200
        assert health_resp.json()["status"] == "ok"

        # Missing token -> 401
        no_auth = client.post("/internal/shutdown")
        assert no_auth.status_code == 401
        assert shutdown_called is False

        # Wrong token -> 401
        bad_auth = client.post(
            "/internal/shutdown",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert bad_auth.status_code == 401
        assert shutdown_called is False

        # Valid Bearer token -> 200 and triggers shutdown callback
        ok_auth = client.post(
            "/internal/shutdown",
            headers={"Authorization": "Bearer test-secret-token-256bit"},
        )
        assert ok_auth.status_code == 200
        assert ok_auth.json() == {"status": "shutting_down"}
        assert shutdown_called is True


def test_missing_token_config_fails_closed_outside_dev_mode(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, auth_token=None, dev_mode=False)
    app = create_app(settings, shutdown_callback=lambda: None)

    with TestClient(app) as client:
        resp = client.post("/internal/shutdown")
        assert resp.status_code == 503
        assert resp.json()["code"] == "auth_not_configured"


def test_dev_mode_allows_tokenless_requests(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, auth_token=None, dev_mode=True)
    app = create_app(settings, shutdown_callback=lambda: None)

    with TestClient(app) as client:
        resp = client.post("/internal/shutdown")
        assert resp.status_code == 200


def test_generate_uuid7_is_rfc9562_and_monotonic() -> None:
    ids = [generate_uuid7() for _ in range(50)]
    for raw in ids:
        parsed = uuid.UUID(raw)
        assert len(raw) == 36
        assert parsed.version == 7
        assert parsed.variant == uuid.RFC_4122
    assert ids == sorted(ids)
    assert len(set(ids)) == 50
