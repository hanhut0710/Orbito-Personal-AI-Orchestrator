"""Tests for planning APIs: hierarchy, Composite FK, RESTRICT delete, DAG, archive flow."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_hierarchy_crud_standalone_and_restrict_delete(api_client: TestClient) -> None:
    goal = api_client.post(
        "/api/v1/goals",
        json={"title": "Ship Orbito MVP", "status": "active", "target_date": "2026-12-31"},
    )
    assert goal.status_code == 201
    goal_id = goal.json()["id"]

    proj_a = api_client.post(
        "/api/v1/projects",
        json={"goal_id": goal_id, "title": "Backend", "priority": "high"},
    )
    proj_b = api_client.post(
        "/api/v1/projects",
        json={"title": "Standalone Side Project"},
    )
    assert proj_a.status_code == 201
    assert proj_b.status_code == 201
    assert proj_b.json()["goal_id"] is None
    proj_a_id = proj_a.json()["id"]
    proj_b_id = proj_b.json()["id"]

    milestone = api_client.post(
        "/api/v1/milestones",
        json={"project_id": proj_a_id, "title": "Milestone 2.2"},
    )
    assert milestone.status_code == 201
    ms_id = milestone.json()["id"]

    # Task with mismatched project_id & milestone_id is rejected
    bad_task = api_client.post(
        "/api/v1/tasks",
        json={"project_id": proj_b_id, "milestone_id": ms_id, "title": "Mismatch"},
    )
    assert bad_task.status_code == 422

    # Task with milestone_id only auto-fills project_id from milestone
    ms_task = api_client.post(
        "/api/v1/tasks",
        json={"milestone_id": ms_id, "title": "Build Undo Engine", "scheduled_date": "2026-12-13"},
    )
    assert ms_task.status_code == 201
    assert ms_task.json()["project_id"] == proj_a_id
    assert ms_task.json()["is_standalone"] is False
    ms_task_id = ms_task.json()["id"]

    # Standalone task (project_id=None)
    inbox_task = api_client.post(
        "/api/v1/tasks",
        json={"title": "Buy USB-C cable", "scheduled_date": "2026-12-13"},
    )
    assert inbox_task.status_code == 201
    assert inbox_task.json()["is_standalone"] is True

    # Filter standalone & scheduled_date
    standalone_list = api_client.get("/api/v1/tasks", params={"standalone_only": True})
    assert [t["title"] for t in standalone_list.json()] == ["Buy USB-C cable"]

    today_list = api_client.get("/api/v1/tasks", params={"scheduled_date": "2026-12-13"})
    assert len(today_list.json()) == 2

    # RESTRICT deletes: Goal, Project, Milestone cannot be deleted while children exist
    assert api_client.delete(f"/api/v1/goals/{goal_id}").status_code == 409
    assert api_client.delete(f"/api/v1/projects/{proj_a_id}").status_code == 409
    assert api_client.delete(f"/api/v1/milestones/{ms_id}").status_code == 409

    # Progress rollup
    done_resp = api_client.patch(f"/api/v1/tasks/{ms_task_id}", json={"status": "done"})
    assert done_resp.status_code == 200
    prog = api_client.get(f"/api/v1/goals/{goal_id}/progress")
    assert prog.status_code == 200
    assert prog.json()["total_tasks"] == 1
    assert prog.json()["completed_tasks"] == 1
    assert prog.json()["completion_ratio"] == 1.0

    # Once children are deleted in bottom-up order, parent deletes succeed
    assert api_client.delete(f"/api/v1/tasks/{ms_task_id}").status_code == 204
    assert api_client.delete(f"/api/v1/milestones/{ms_id}").status_code == 204
    assert api_client.delete(f"/api/v1/projects/{proj_a_id}").status_code == 204
    assert api_client.delete(f"/api/v1/goals/{goal_id}").status_code == 204


def test_cross_project_dag_cycle_detection_and_computed_blocking(api_client: TestClient) -> None:
    proj_1 = api_client.post("/api/v1/projects", json={"title": "Project 1"}).json()["id"]
    proj_2 = api_client.post("/api/v1/projects", json={"title": "Project 2"}).json()["id"]

    t1 = api_client.post("/api/v1/tasks", json={"project_id": proj_1, "title": "Task 1"}).json()[
        "id"
    ]
    t2 = api_client.post("/api/v1/tasks", json={"project_id": proj_2, "title": "Task 2"}).json()[
        "id"
    ]
    t3 = api_client.post("/api/v1/tasks", json={"title": "Standalone Task 3"}).json()["id"]

    # Self-dependency rejected
    r_self = api_client.post(f"/api/v1/tasks/{t1}/dependencies", json={"depends_on_task_id": t1})
    assert r_self.status_code == 422

    # Cross-project & standalone DAG: t1 -> t2 -> t3
    r12 = api_client.post(f"/api/v1/tasks/{t1}/dependencies", json={"depends_on_task_id": t2})
    assert r12.status_code == 201
    r23 = api_client.post(f"/api/v1/tasks/{t2}/dependencies", json={"depends_on_task_id": t3})
    assert r23.status_code == 201

    # Direct 2-node cycle rejected (t2 -> t1)
    r21 = api_client.post(f"/api/v1/tasks/{t2}/dependencies", json={"depends_on_task_id": t1})
    assert r21.status_code == 422
    # Transitive 3-node cycle rejected (t3 -> t1)
    r31 = api_client.post(f"/api/v1/tasks/{t3}/dependencies", json={"depends_on_task_id": t1})
    assert r31.status_code == 422

    # Dynamic blocking state: t1 is blocked by t2, t2 is blocked by t3, t3 is unblocked
    assert api_client.get(f"/api/v1/tasks/{t1}").json()["is_blocked_by_dependencies"] is True
    assert api_client.get(f"/api/v1/tasks/{t2}").json()["is_blocked_by_dependencies"] is True
    assert api_client.get(f"/api/v1/tasks/{t3}").json()["is_blocked_by_dependencies"] is False

    # Completing t3 automatically unblocks t2 without manual status mutation
    api_client.patch(f"/api/v1/tasks/{t3}", json={"status": "done"})
    t2_state = api_client.get(f"/api/v1/tasks/{t2}").json()
    assert t2_state["is_blocked_by_dependencies"] is False
    assert t2_state["blocking_task_ids"] == []


def test_archive_blocking_task_requires_confirmation_then_unlinks(api_client: TestClient) -> None:
    prereq = api_client.post("/api/v1/tasks", json={"title": "Prerequisite Task"}).json()["id"]
    dependent = api_client.post("/api/v1/tasks", json={"title": "Dependent Task"}).json()["id"]

    api_client.post(
        f"/api/v1/tasks/{dependent}/dependencies",
        json={"depends_on_task_id": prereq},
    )

    # First archive attempt without confirmation returns 409 warning with dependent task details
    warn = api_client.post(f"/api/v1/tasks/{prereq}/archive")
    assert warn.status_code == 409
    assert warn.json()["code"] == "task_blocks_dependents"
    assert [d["id"] for d in warn.json()["details"]["dependent_tasks"]] == [dependent]

    # Confirmed archive unlinks dependency and archives the task atomically
    confirmed = api_client.post(
        f"/api/v1/tasks/{prereq}/archive",
        json={"force_unlink_dependencies": True},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["archived_at"] is not None

    deps_after = api_client.get(f"/api/v1/tasks/{dependent}/dependencies").json()
    assert deps_after == []
    dep_state = api_client.get(f"/api/v1/tasks/{dependent}").json()
    assert dep_state["is_blocked_by_dependencies"] is False
