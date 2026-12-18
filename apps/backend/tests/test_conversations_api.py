"""Tests for conversations API: Exclusive Arc, messages, cross-thread summaries."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_conversation_exclusive_arc_and_set_null_on_project_delete(
    api_client: TestClient,
) -> None:
    goal_id = api_client.post("/api/v1/goals", json={"title": "Career Growth"}).json()["id"]
    proj_id = api_client.post("/api/v1/projects", json={"title": "Orbito App"}).json()["id"]

    # Reject setting both goal_id and project_id on create
    bad = api_client.post(
        "/api/v1/conversations",
        json={"title": "Invalid", "goal_id": goal_id, "project_id": proj_id},
    )
    assert bad.status_code == 422

    # Valid project-scoped conversation
    conv = api_client.post(
        "/api/v1/conversations",
        json={"title": "Orbito Architecture", "project_id": proj_id},
    )
    assert conv.status_code == 201
    conv_id = conv.json()["id"]

    # Reject updating goal_id while project_id is still set
    bad_patch = api_client.patch(f"/api/v1/conversations/{conv_id}", json={"goal_id": goal_id})
    assert bad_patch.status_code == 422

    # Deleting the empty project keeps the conversation with project_id=None
    assert api_client.delete(f"/api/v1/projects/{proj_id}").status_code == 204
    after = api_client.get(f"/api/v1/conversations/{conv_id}").json()
    assert after["project_id"] is None


def test_conversation_messages_and_cross_thread_summaries(api_client: TestClient) -> None:
    c1 = api_client.post("/api/v1/conversations", json={"title": "Sprint Planning"}).json()["id"]
    c2 = api_client.post("/api/v1/conversations", json={"title": "Study Schedule"}).json()["id"]
    c3 = api_client.post("/api/v1/conversations", json={"title": "Archived Thread"}).json()["id"]

    # Add messages in order
    m1 = api_client.post(
        f"/api/v1/conversations/{c1}/messages",
        json={"role": "user", "content": "Help me schedule Milestone 2.3"},
    )
    m2 = api_client.post(
        f"/api/v1/conversations/{c1}/messages",
        json={"role": "assistant", "content": "Proposed 3 tasks for Sunday morning."},
    )
    assert m1.status_code == 201
    assert m2.status_code == 201

    msgs = api_client.get(f"/api/v1/conversations/{c1}/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]

    # Update summaries on c1, c2, c3, then archive c3
    api_client.put(
        f"/api/v1/conversations/{c1}/summary",
        json={"summary": "Blocked Sunday morning for Orbito Milestone 2.3."},
    )
    api_client.put(
        f"/api/v1/conversations/{c2}/summary",
        json={"summary": "Reserved Sunday evening for algorithms review."},
    )
    api_client.put(
        f"/api/v1/conversations/{c3}/summary",
        json={"summary": "Old archived summary."},
    )
    api_client.post(f"/api/v1/conversations/{c3}/archive")

    # Cross-thread summary retrieval for c1 excludes c1 itself and archived c3
    summaries = api_client.get(
        "/api/v1/conversations/summaries",
        params={"exclude_conversation_id": c1},
    ).json()
    assert [s["id"] for s in summaries] == [c2]
    assert "algorithms" in summaries[0]["summary"]


def test_conversation_create_omitted_title_defaults_to_placeholder(
    api_client: TestClient,
) -> None:
    created = api_client.post("/api/v1/conversations", json={})
    assert created.status_code == 201
    assert created.json()["title"] == "Hội thoại mới"

    created_null = api_client.post("/api/v1/conversations", json={"title": None})
    assert created_null.status_code == 201
    assert created_null.json()["title"] == "Hội thoại mới"
