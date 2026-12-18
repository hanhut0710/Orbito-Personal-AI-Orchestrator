"""Tests for human-in-the-loop memories and SQLite FTS5 retrieval (ADR-0004)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_memory_hitl_approval_and_fts5_scope_filtering(api_client: TestClient) -> None:
    p1 = api_client.post("/api/v1/projects", json={"title": "Orbito"}).json()["id"]
    p2 = api_client.post("/api/v1/projects", json={"title": "Thesis"}).json()["id"]

    # 1. Agent proposes a memory -> pending_review (MUST NOT appear in active FTS5 search)
    proposed = api_client.post(
        "/api/v1/memories/proposals",
        json={
            "content": "Prefer FastAPI modular monolith with SQLite FTS5",
            "memory_type": "project_note",
            "project_id": p1,
        },
    )
    assert proposed.status_code == 201
    prop_id = proposed.json()["id"]
    assert proposed.json()["status"] == "pending_review"

    before_approval = api_client.get("/api/v1/memories/search", params={"q": "FastAPI"}).json()
    assert before_approval == []

    # 2. User approves -> immediately searchable via FTS5
    approved = api_client.post(f"/api/v1/memories/{prop_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "active"

    # Re-approving an already active memory fails with 409
    assert api_client.post(f"/api/v1/memories/{prop_id}/approve").status_code == 409

    # 3. Rejected proposal stays excluded from active search
    rejected_prop = api_client.post(
        "/api/v1/memories/proposals",
        json={"content": "Use FastAPI with MongoDB cloud", "project_id": p1},
    ).json()["id"]
    assert api_client.post(f"/api/v1/memories/{rejected_prop}/reject").status_code == 200

    # 4. Global active memory & Project P2 active memory
    global_mem = api_client.post(
        "/api/v1/memories",
        json={
            "content": "Never schedule FastAPI deep work after 21:00",
            "memory_type": "constraint",
        },
    ).json()["id"]
    p2_mem = api_client.post(
        "/api/v1/memories",
        json={
            "content": "Thesis uses FastAPI benchmark scripts",
            "memory_type": "project_note",
            "project_id": p2,
        },
    ).json()["id"]

    # Search scoped to P1 + global returns prop_id & global_mem, excludes P2 and rejected
    p1_results = api_client.get(
        "/api/v1/memories/search",
        params={"q": "FastAPI", "project_id": p1, "include_global": True},
    ).json()
    assert {r["id"] for r in p1_results} == {prop_id, global_mem}

    # Search scoped strictly to P1 (include_global=False) returns only prop_id
    p1_only = api_client.get(
        "/api/v1/memories/search",
        params={"q": "FastAPI", "project_id": p1, "include_global": False},
    ).json()
    assert [r["id"] for r in p1_only] == [prop_id]

    # Search with punctuation/FTS operators does not break SQLite FTS5 and ranks best match first
    punct_search = api_client.get(
        "/api/v1/memories/search",
        params={"q": "FastAPI: (FTS5) - *monolith*!"},
    )
    assert punct_search.status_code == 200
    punct_ids = [r["id"] for r in punct_search.json()]
    assert punct_ids[0] == prop_id
    assert rejected_prop not in punct_ids

    # Updating memory content refreshes FTS5 index; archiving hides it from active search
    api_client.patch(
        f"/api/v1/memories/{p2_mem}",
        json={"content": "Thesis uses Rust benchmarking"},
    )
    rust_hits = api_client.get("/api/v1/memories/search", params={"q": "Rust"}).json()
    assert [r["id"] for r in rust_hits] == [p2_mem]

    api_client.post(f"/api/v1/memories/{p2_mem}/archive")
    after_archive = api_client.get("/api/v1/memories/search", params={"q": "Rust"}).json()
    assert after_archive == []


def test_fts5_or_matching_long_vietnamese_prompt_and_hitl_filtering(
    api_client: TestClient,
) -> None:
    """Long Vietnamese prompts match active memories via OR + BM25; HITL drafts stay excluded."""
    active_mem = api_client.post(
        "/api/v1/memories",
        json={
            "content": "Tôi không làm việc sau 21h tối để giữ sức khỏe và ngủ sớm",
            "memory_type": "constraint",
        },
    ).json()["id"]
    pending_mem = api_client.post(
        "/api/v1/memories/proposals",
        json={
            "content": "Không xếp lịch học tiếng Anh vào buổi tối muộn",
            "memory_type": "preference",
        },
    ).json()["id"]
    rejected_mem = api_client.post(
        "/api/v1/memories/proposals",
        json={
            "content": "Ưu tiên làm việc buổi tối sau 21h mỗi ngày",
            "memory_type": "preference",
        },
    ).json()["id"]
    assert api_client.post(f"/api/v1/memories/{rejected_mem}/reject").status_code == 200

    long_prompt = (
        "Hãy giúp tôi sắp xếp lịch ôn tập thi cuối kỳ trong tuần này vào buổi tối nhé"
    )
    hits = api_client.get("/api/v1/memories/search", params={"q": long_prompt}).json()
    hit_ids = [item["id"] for item in hits]
    assert active_mem in hit_ids
    assert pending_mem not in hit_ids
    assert rejected_mem not in hit_ids
