"""Tests for singleton user_preferences API."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_preferences_auto_initializes_and_updates(api_client: TestClient) -> None:
    initial = api_client.get("/api/v1/preferences")
    assert initial.status_code == 200
    body = initial.json()
    assert body["id"] == 1
    assert body["default_approval_mode"] == "always_ask"
    assert body["work_day_start"] == "09:00"

    updated = api_client.patch(
        "/api/v1/preferences",
        json={
            "ollama_model": "qwen2.5:14b",
            "timezone": "Asia/Ho_Chi_Minh",
            "work_day_start": "08:30",
            "work_day_end": "17:30",
            "default_approval_mode": "auto_tier1",
        },
    )
    assert updated.status_code == 200
    u = updated.json()
    assert u["ollama_model"] == "qwen2.5:14b"
    assert u["timezone"] == "Asia/Ho_Chi_Minh"
    assert u["default_approval_mode"] == "auto_tier1"

    # Reject invalid HH:MM format and invalid approval mode
    bad_time = api_client.patch("/api/v1/preferences", json={"work_day_start": "25:99"})
    assert bad_time.status_code == 422

    bad_mode = api_client.patch("/api/v1/preferences", json={"default_approval_mode": "yolo"})
    assert bad_mode.status_code == 422
