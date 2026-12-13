"""Tests for split user/agent action logs and Scoped Reversible Undo engine (ADR-0001)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from orbito.modules.audit.service import AuditService
from orbito.shared.clock import utc_now_iso
from orbito.shared.ids import generate_uuid7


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


def test_undo_agent_proposal_group_reverts_hierarchy_in_reverse_order(
    api_client: TestClient,
) -> None:
    """Undo of an executed multi-step agent proposal reverts dep -> tasks -> milestone cleanly."""
    proj_id = api_client.post("/api/v1/projects", json={"title": "Agent Plan Project"}).json()["id"]
    conv_id = api_client.post(
        "/api/v1/conversations",
        json={"title": "Plan Milestone", "project_id": proj_id},
    ).json()["id"]

    # Simulate an executed agent proposal group creating 1 milestone + 2 tasks + 1 dependency
    ms = api_client.post(
        "/api/v1/milestones",
        json={"project_id": proj_id, "title": "Agent Milestone"},
    ).json()
    t1 = api_client.post(
        "/api/v1/tasks",
        json={"project_id": proj_id, "milestone_id": ms["id"], "title": "Agent Task 1"},
    ).json()
    t2 = api_client.post(
        "/api/v1/tasks",
        json={"project_id": proj_id, "milestone_id": ms["id"], "title": "Agent Task 2"},
    ).json()
    api_client.post(
        f"/api/v1/tasks/{t2['id']}/dependencies",
        json={"depends_on_task_id": t1["id"]},
    )

    run_id = generate_uuid7()
    group_id = generate_uuid7()
    now = utc_now_iso()

    session = api_client.app.state.session_factory()  # type: ignore[attr-defined]
    try:
        audit = AuditService(session)
        audit.record_agent_action(
            conversation_id=conv_id,
            run_id=run_id,
            proposal_group_id=group_id,
            tool_name="create_milestone",
            action_type="create",
            risk_level="tier2",
            approval_status="executed",
            target_entity_type="milestone",
            target_entity_id=ms["id"],
            target_title=ms["title"],
            after_version=1,
            request_payload={"title": ms["title"]},
            after_state=ms,
            executed_at=now,
        )
        audit.record_agent_action(
            conversation_id=conv_id,
            run_id=run_id,
            proposal_group_id=group_id,
            tool_name="create_task",
            action_type="create",
            risk_level="tier2",
            approval_status="executed",
            target_entity_type="task",
            target_entity_id=t1["id"],
            target_title=t1["title"],
            after_version=1,
            request_payload={"title": t1["title"]},
            after_state=t1,
            executed_at=now,
        )
        audit.record_agent_action(
            conversation_id=conv_id,
            run_id=run_id,
            proposal_group_id=group_id,
            tool_name="create_task",
            action_type="create",
            risk_level="tier2",
            approval_status="executed",
            target_entity_type="task",
            target_entity_id=t2["id"],
            target_title=t2["title"],
            after_version=1,
            request_payload={"title": t2["title"]},
            after_state=t2,
            executed_at=now,
        )
        audit.record_agent_action(
            conversation_id=conv_id,
            run_id=run_id,
            proposal_group_id=group_id,
            tool_name="add_task_dependency",
            action_type="add_dep",
            risk_level="tier2",
            approval_status="executed",
            target_entity_type="task_dependency",
            target_entity_id=t2["id"],
            target_title="Agent Task 2 -> Agent Task 1",
            after_version=None,
            request_payload={"task_id": t2["id"], "depends_on_task_id": t1["id"]},
            after_state={"task_id": t2["id"], "depends_on_task_id": t1["id"]},
            executed_at=now,
        )
        pending_log = audit.record_agent_action(
            conversation_id=conv_id,
            run_id=run_id,
            proposal_group_id=group_id,
            tool_name="create_task",
            action_type="create",
            risk_level="tier1",
            approval_status="rejected",
            target_entity_type="task",
            target_entity_id=None,
            target_title="Rejected Task",
            request_payload={"title": "Rejected Task"},
        )
        session.commit()
        rejected_log_id = pending_log.id
    finally:
        session.close()

    # Non-executed agent log cannot be undone individually
    bad_undo = api_client.post(f"/api/v1/audit/agent-actions/{rejected_log_id}/undo")
    assert bad_undo.status_code == 409
    assert bad_undo.json()["code"] == "undo_not_supported"

    # Undo the whole proposal group atomically in reverse order (dep -> t2 -> t1 -> ms)
    group_undo = api_client.post(f"/api/v1/audit/agent-proposal-groups/{group_id}/undo")
    assert group_undo.status_code == 200
    assert group_undo.json()["batch_id"] == group_id
    assert len(group_undo.json()["undone_log_ids"]) == 4

    # All created entities are cleanly removed without violating ON DELETE RESTRICT
    assert api_client.get(f"/api/v1/tasks/{t2['id']}").status_code == 404
    assert api_client.get(f"/api/v1/tasks/{t1['id']}").status_code == 404
    assert api_client.get(f"/api/v1/milestones/{ms['id']}").status_code == 404
