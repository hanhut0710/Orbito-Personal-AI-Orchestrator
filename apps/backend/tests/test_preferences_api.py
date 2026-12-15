"""Tests for singleton user_preferences API and Gemini API key credential hygiene (ADR-0005)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


def test_preferences_auto_initializes_and_updates(api_client: TestClient) -> None:
    initial = api_client.get("/api/v1/preferences")
    assert initial.status_code == 200
    body = initial.json()
    assert body["id"] == 1
    assert body["llm_base_url"] == "https://generativelanguage.googleapis.com/v1beta"
    assert body["llm_model"] == "gemini-3.5-flash-lite"
    assert body["llm_api_key_configured"] is False
    assert body["llm_api_key_masked"] is None
    assert body["default_approval_mode"] == "always_ask"
    assert body["work_day_start"] == "09:00"

    updated = api_client.patch(
        "/api/v1/preferences",
        json={
            "llm_model": "gemini-3.5-flash",
            "timezone": "Asia/Ho_Chi_Minh",
            "work_day_start": "08:30",
            "work_day_end": "17:30",
            "default_approval_mode": "auto_tier1",
        },
    )
    assert updated.status_code == 200
    u = updated.json()
    assert u["llm_model"] == "gemini-3.5-flash"
    assert u["timezone"] == "Asia/Ho_Chi_Minh"
    assert u["default_approval_mode"] == "auto_tier1"

    # Reject unsupported model, invalid URL, invalid HH:MM format, and invalid approval mode
    bad_model = api_client.patch("/api/v1/preferences", json={"llm_model": "gemini-2.5-pro"})
    assert bad_model.status_code == 422

    bad_url = api_client.patch("/api/v1/preferences", json={"llm_base_url": "ftp://example.com"})
    assert bad_url.status_code == 422

    bad_time = api_client.patch("/api/v1/preferences", json={"work_day_start": "25:99"})
    assert bad_time.status_code == 422

    bad_mode = api_client.patch("/api/v1/preferences", json={"default_approval_mode": "yolo"})
    assert bad_mode.status_code == 422


def test_preferences_api_key_masked_and_never_stored_in_sqlite(
    api_client: TestClient,
    tmp_path: Path,
) -> None:
    raw_secret = "AIzaSyTestSecretKeyValue9876547x9Q"

    # Reject blank API keys
    blank_resp = api_client.put("/api/v1/preferences/llm-api-key", json={"api_key": "   "})
    assert blank_resp.status_code == 422

    # Store API key in SecretStoreProtocol -> returns masked value only
    saved = api_client.put("/api/v1/preferences/llm-api-key", json={"api_key": raw_secret})
    assert saved.status_code == 200
    saved_body = saved.json()
    assert saved_body["llm_api_key_configured"] is True
    assert saved_body["llm_api_key_masked"] == "AIza...7x9Q"
    assert raw_secret not in saved.text

    # GET /api/v1/preferences never exposes raw key
    fetched = api_client.get("/api/v1/preferences")
    assert fetched.status_code == 200
    assert fetched.json()["llm_api_key_configured"] is True
    assert fetched.json()["llm_api_key_masked"] == "AIza...7x9Q"
    assert raw_secret not in fetched.text

    # Verify raw secret is NEVER persisted anywhere inside orbito.db
    db_bytes = (tmp_path / "orbito.db").read_bytes()
    assert raw_secret.encode("utf-8") not in db_bytes

    # Delete API key cleanly (and verify idempotent second delete)
    deleted = api_client.delete("/api/v1/preferences/llm-api-key")
    assert deleted.status_code == 200
    assert deleted.json()["llm_api_key_configured"] is False
    assert deleted.json()["llm_api_key_masked"] is None

    deleted_again = api_client.delete("/api/v1/preferences/llm-api-key")
    assert deleted_again.status_code == 200
    assert deleted_again.json()["llm_api_key_configured"] is False
