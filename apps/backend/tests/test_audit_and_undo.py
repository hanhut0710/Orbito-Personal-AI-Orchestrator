"""Tests for split user_action_logs and Scoped Reversible Undo engine (ADR-0001)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_undo_update_and_archive_preserves_prior_status(api_client: TestClient) -> None:
    task = api_client.post(
        "/api/v1/tasks",
        json={"title": "Draft API", "status": "in_progress"},
    ).json()
    task_id = task["id"]
    assert task["version"] == 1

    # Update title -> version 2
    updated = api_client.patch(f"/api/v1/tasks/{task_id}", json={"title": "Finalize API"}).json()
    assert updated["version"] == 2

    # Archive task -> version 3 (status stays 'in_progress')
    archived = api_client.post(f"/api/v1/tasks/{task_id}/archive").json()
    assert archived["version"] == 3
    assert archived["archived_at"] is not None
    assert archived["status"] == "in_progress"

    logs = api_client.get(
        "/api/v1/audit/user-actions",
        params={"target_entity_id": task_id},
    ).json()
    archive_log = next(entry for entry in logs if entry["action_type"] == "archive")
    update_log = next(entry for entry in logs if entry["action_type"] == "update")

    # Trying to undo older update while entity is at version 3 must fail with version conflict
    stale_undo = api_client.post(f"/api/v1/audit/user-actions/{update_log['id']}/undo")
    assert stale_undo.status_code == 409
    assert stale_undo.json()["code"] == "undo_version_conflict"

    # Undo latest archive succeeds, restores archived_at=None and preserves status='in_progress'
    undo_archive = api_client.post(f"/api/v1/audit/user-actions/{archive_log['id']}/undo")
    assert undo_archive.status_code == 200
    restored = api_client.get(f"/api/v1/tasks/{task_id}").json()
    assert restored["archived_at"] is None
    assert restored["status"] == "in_progress"
    assert restored["version"] == 4

    # Re-undoing the same log entry fails with already_undone
    dup_undo = api_client.post(f"/api/v1/audit/user-actions/{archive_log['id']}/undo")
    assert dup_undo.status_code == 409
    assert dup_undo.json()["code"] == "already_undone"


def test_undo_create_and_hard_delete_not_undoable(api_client: TestClient) -> None:
    goal = api_client.post("/api/v1/goals", json={"title": "Temporary Goal"}).json()
    goal_id = goal["id"]

    logs = api_client.get(
        "/api/v1/audit/user-actions",
        params={"target_entity_id": goal_id},
    ).json()
    create_log_id = logs[0]["id"]

    # Undo create deletes the newly created goal
    res = api_client.post(f"/api/v1/audit/user-actions/{create_log_id}/undo")
    assert res.status_code == 200
    assert api_client.get(f"/api/v1/goals/{goal_id}").status_code == 404

    # Hard delete cannot be undone
    t = api_client.post("/api/v1/tasks", json={"title": "Permanent delete test"}).json()
    api_client.delete(f"/api/v1/tasks/{t['id']}")
    t_logs = api_client.get(
        "/api/v1/audit/user-actions",
        params={"target_entity_id": t["id"]},
    ).json()
    delete_log = next(entry for entry in t_logs if entry["action_type"] == "delete")

    undo_del = api_client.post(f"/api/v1/audit/user-actions/{delete_log['id']}/undo")
    assert undo_del.status_code == 409
    assert undo_del.json()["code"] == "undo_not_supported"


def test_undo_atomic_batch_archive_restores_task_and_dependencies(api_client: TestClient) -> None:
    prereq = api_client.post("/api/v1/tasks", json={"title": "Prereq"}).json()["id"]
    dependent = api_client.post("/api/v1/tasks", json={"title": "Dependent"}).json()["id"]

    api_client.post(
        f"/api/v1/tasks/{dependent}/dependencies",
        json={"depends_on_task_id": prereq},
    )

    # Archive prereq with force_unlink_dependencies=True creates an atomic batch
    archived = api_client.post(
        f"/api/v1/tasks/{prereq}/archive",
        json={"force_unlink_dependencies": True},
    )
    assert archived.status_code == 200
    assert api_client.get(f"/api/v1/tasks/{dependent}/dependencies").json() == []

    # Locate the archive log (which shares batch_id with remove_dep)
    logs = api_client.get(
        "/api/v1/audit/user-actions",
        params={"target_entity_id": prereq},
    ).json()
    archive_log = next(entry for entry in logs if entry["action_type"] == "archive")
    assert archive_log["batch_id"] is not None

    # Undoing the archive log automatically reverts the whole batch atomically!
    undo_resp = api_client.post(f"/api/v1/audit/user-actions/{archive_log['id']}/undo")
    assert undo_resp.status_code == 200
    assert undo_resp.json()["batch_id"] == archive_log["batch_id"]
    assert len(undo_resp.json()["undone_log_ids"]) == 2

    # Both the task and the removed dependency edge are restored
    restored_prereq = api_client.get(f"/api/v1/tasks/{prereq}").json()
    assert restored_prereq["archived_at"] is None

    restored_deps = api_client.get(f"/api/v1/tasks/{dependent}/dependencies").json()
    assert len(restored_deps) == 1
    assert restored_deps[0]["depends_on_task_id"] == prereq
    assert api_client.get(f"/api/v1/tasks/{dependent}").json()["is_blocked_by_dependencies"] is True
