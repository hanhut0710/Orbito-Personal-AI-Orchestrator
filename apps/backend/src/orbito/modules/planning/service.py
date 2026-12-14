"""Application service for the planning module (Goals, Projects, Milestones, Tasks, DAG)."""

from __future__ import annotations

from collections import deque
from typing import Any

from sqlalchemy.orm import Session

from orbito.modules.audit.service import AuditService
from orbito.modules.planning.models import Goal, Milestone, Project, Task, TaskDependency
from orbito.modules.planning.repository import PlanningRepository
from orbito.modules.planning.schemas import (
    GoalCreate,
    GoalResponse,
    GoalUpdate,
    MilestoneCreate,
    MilestoneResponse,
    MilestoneUpdate,
    ProgressSummaryResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    TaskCreate,
    TaskDependencyResponse,
    TaskResponse,
    TaskUpdate,
)
from orbito.shared.clock import utc_now_iso
from orbito.shared.errors import ConflictError, NotFoundError, ValidationError
from orbito.shared.ids import generate_uuid7


def _snapshot_goal(g: Goal) -> dict[str, Any]:
    return {
        "id": g.id,
        "title": g.title,
        "description": g.description,
        "status": g.status,
        "target_date": g.target_date,
        "version": g.version,
        "archived_at": g.archived_at,
        "created_at": g.created_at,
        "updated_at": g.updated_at,
    }


def _snapshot_project(p: Project) -> dict[str, Any]:
    return {
        "id": p.id,
        "goal_id": p.goal_id,
        "title": p.title,
        "description": p.description,
        "status": p.status,
        "priority": p.priority,
        "version": p.version,
        "archived_at": p.archived_at,
        "created_at": p.created_at,
        "updated_at": p.updated_at,
    }


def _snapshot_milestone(m: Milestone) -> dict[str, Any]:
    return {
        "id": m.id,
        "project_id": m.project_id,
        "title": m.title,
        "description": m.description,
        "status": m.status,
        "target_date": m.target_date,
        "version": m.version,
        "archived_at": m.archived_at,
        "created_at": m.created_at,
        "updated_at": m.updated_at,
    }


def _snapshot_task(t: Task) -> dict[str, Any]:
    return {
        "id": t.id,
        "project_id": t.project_id,
        "milestone_id": t.milestone_id,
        "title": t.title,
        "description": t.description,
        "status": t.status,
        "priority": t.priority,
        "scheduled_date": t.scheduled_date,
        "due_date": t.due_date,
        "version": t.version,
        "archived_at": t.archived_at,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
    }


class _NullAuditService:
    """No-op user audit sink used when AI agent tools log to agent_action_logs instead."""

    def record_user_action(self, **_kwargs: Any) -> None:
        return None


class PlanningService:
    """Owns all business invariants, DAG cycle detection, and transactional audit logging."""

    def __init__(self, session: Session, *, record_user_log: bool = True) -> None:
        self._session = session
        self._repo = PlanningRepository(session)
        self._audit: AuditService | _NullAuditService = (
            AuditService(session) if record_user_log else _NullAuditService()
        )

    # ------------------------------------------------------------------
    # Goals
    # ------------------------------------------------------------------
    def create_goal(self, payload: GoalCreate) -> GoalResponse:
        now = utc_now_iso()
        goal = Goal(
            id=generate_uuid7(),
            title=payload.title,
            description=payload.description,
            status=payload.status,
            target_date=payload.target_date,
            version=1,
            created_at=now,
            updated_at=now,
        )
        self._repo.add_goal(goal)
        self._audit.record_user_action(
            action_type="create",
            target_entity_type="goal",
            target_entity_id=goal.id,
            target_title=goal.title,
            after_version=goal.version,
            before_state=None,
            after_state=_snapshot_goal(goal),
        )
        self._session.commit()
        return GoalResponse.model_validate(goal)

    def get_goal(self, goal_id: str) -> GoalResponse:
        return GoalResponse.model_validate(self._require_goal(goal_id))

    def list_goals(
        self,
        *,
        include_archived: bool = False,
        status: str | None = None,
    ) -> list[GoalResponse]:
        rows = self._repo.list_goals(include_archived=include_archived, status=status)
        return [GoalResponse.model_validate(r) for r in rows]

    def update_goal(self, goal_id: str, payload: GoalUpdate) -> GoalResponse:
        goal = self._require_goal(goal_id)
        before = _snapshot_goal(goal)
        updates = payload.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            setattr(goal, field_name, value)
        goal.version += 1
        goal.updated_at = utc_now_iso()

        self._audit.record_user_action(
            action_type="update",
            target_entity_type="goal",
            target_entity_id=goal.id,
            target_title=goal.title,
            after_version=goal.version,
            before_state=before,
            after_state=_snapshot_goal(goal),
        )
        self._session.commit()
        return GoalResponse.model_validate(goal)

    def archive_goal(self, goal_id: str) -> GoalResponse:
        goal = self._require_goal(goal_id)
        if goal.archived_at is not None:
            raise ConflictError("Goal is already archived.", code="already_archived")
        before = _snapshot_goal(goal)
        now = utc_now_iso()
        goal.archived_at = now
        goal.version += 1
        goal.updated_at = now
        self._audit.record_user_action(
            action_type="archive",
            target_entity_type="goal",
            target_entity_id=goal.id,
            target_title=goal.title,
            after_version=goal.version,
            before_state=before,
            after_state=_snapshot_goal(goal),
        )
        self._session.commit()
        return GoalResponse.model_validate(goal)

    def unarchive_goal(self, goal_id: str) -> GoalResponse:
        goal = self._require_goal(goal_id)
        if goal.archived_at is None:
            raise ConflictError("Goal is not archived.", code="not_archived")
        before = _snapshot_goal(goal)
        goal.archived_at = None
        goal.version += 1
        goal.updated_at = utc_now_iso()
        self._audit.record_user_action(
            action_type="unarchive",
            target_entity_type="goal",
            target_entity_id=goal.id,
            target_title=goal.title,
            after_version=goal.version,
            before_state=before,
            after_state=_snapshot_goal(goal),
        )
        self._session.commit()
        return GoalResponse.model_validate(goal)

    def delete_goal(self, goal_id: str) -> None:
        goal = self._require_goal(goal_id)
        project_count = self._repo.count_goal_projects(goal_id)
        if project_count > 0:
            raise ConflictError(
                "Cannot delete goal while projects still reference it.",
                code="has_children",
                details={"project_count": project_count},
            )
        before = _snapshot_goal(goal)
        self._repo.delete_goal(goal)
        self._audit.record_user_action(
            action_type="delete",
            target_entity_type="goal",
            target_entity_id=goal_id,
            target_title=goal.title,
            after_version=None,
            before_state=before,
            after_state=None,
        )
        self._session.commit()

    def get_goal_progress(self, goal_id: str) -> ProgressSummaryResponse:
        self._require_goal(goal_id)
        tasks = self._repo.list_active_tasks_for_goal(goal_id)
        return self._build_progress("goal", goal_id, tasks)

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    def create_project(self, payload: ProjectCreate) -> ProjectResponse:
        if payload.goal_id is not None:
            self._require_goal(payload.goal_id)
        now = utc_now_iso()
        project = Project(
            id=generate_uuid7(),
            goal_id=payload.goal_id,
            title=payload.title,
            description=payload.description,
            status=payload.status,
            priority=payload.priority,
            version=1,
            created_at=now,
            updated_at=now,
        )
        self._repo.add_project(project)
        self._audit.record_user_action(
            action_type="create",
            target_entity_type="project",
            target_entity_id=project.id,
            target_title=project.title,
            after_version=project.version,
            before_state=None,
            after_state=_snapshot_project(project),
        )
        self._session.commit()
        return ProjectResponse.model_validate(project)

    def get_project(self, project_id: str) -> ProjectResponse:
        return ProjectResponse.model_validate(self._require_project(project_id))

    def list_projects(
        self,
        *,
        goal_id: str | None = None,
        include_archived: bool = False,
        status: str | None = None,
    ) -> list[ProjectResponse]:
        rows = self._repo.list_projects(
            goal_id=goal_id,
            include_archived=include_archived,
            status=status,
        )
        return [ProjectResponse.model_validate(r) for r in rows]

    def update_project(self, project_id: str, payload: ProjectUpdate) -> ProjectResponse:
        project = self._require_project(project_id)
        updates = payload.model_dump(exclude_unset=True)
        if "goal_id" in updates and updates["goal_id"] is not None:
            self._require_goal(updates["goal_id"])
        before = _snapshot_project(project)
        for field_name, value in updates.items():
            setattr(project, field_name, value)
        project.version += 1
        project.updated_at = utc_now_iso()

        self._audit.record_user_action(
            action_type="update",
            target_entity_type="project",
            target_entity_id=project.id,
            target_title=project.title,
            after_version=project.version,
            before_state=before,
            after_state=_snapshot_project(project),
        )
        self._session.commit()
        return ProjectResponse.model_validate(project)

    def archive_project(self, project_id: str) -> ProjectResponse:
        project = self._require_project(project_id)
        if project.archived_at is not None:
            raise ConflictError("Project is already archived.", code="already_archived")
        before = _snapshot_project(project)
        now = utc_now_iso()
        project.archived_at = now
        project.version += 1
        project.updated_at = now
        self._audit.record_user_action(
            action_type="archive",
            target_entity_type="project",
            target_entity_id=project.id,
            target_title=project.title,
            after_version=project.version,
            before_state=before,
            after_state=_snapshot_project(project),
        )
        self._session.commit()
        return ProjectResponse.model_validate(project)

    def unarchive_project(self, project_id: str) -> ProjectResponse:
        project = self._require_project(project_id)
        if project.archived_at is None:
            raise ConflictError("Project is not archived.", code="not_archived")
        before = _snapshot_project(project)
        project.archived_at = None
        project.version += 1
        project.updated_at = utc_now_iso()
        self._audit.record_user_action(
            action_type="unarchive",
            target_entity_type="project",
            target_entity_id=project.id,
            target_title=project.title,
            after_version=project.version,
            before_state=before,
            after_state=_snapshot_project(project),
        )
        self._session.commit()
        return ProjectResponse.model_validate(project)

    def delete_project(self, project_id: str) -> None:
        project = self._require_project(project_id)
        milestone_count = self._repo.count_project_milestones(project_id)
        task_count = self._repo.count_project_tasks(project_id)
        if milestone_count > 0 or task_count > 0:
            raise ConflictError(
                "Cannot delete project while milestones or tasks still belong to it.",
                code="has_children",
                details={"milestone_count": milestone_count, "task_count": task_count},
            )
        before = _snapshot_project(project)
        self._repo.delete_project(project)
        self._audit.record_user_action(
            action_type="delete",
            target_entity_type="project",
            target_entity_id=project_id,
            target_title=project.title,
            after_version=None,
            before_state=before,
            after_state=None,
        )
        self._session.commit()

    def get_project_progress(self, project_id: str) -> ProgressSummaryResponse:
        self._require_project(project_id)
        tasks = self._repo.list_tasks(project_id=project_id, include_archived=False)
        return self._build_progress("project", project_id, tasks)

    # ------------------------------------------------------------------
    # Milestones
    # ------------------------------------------------------------------
    def create_milestone(self, payload: MilestoneCreate) -> MilestoneResponse:
        self._require_project(payload.project_id)
        now = utc_now_iso()
        milestone = Milestone(
            id=generate_uuid7(),
            project_id=payload.project_id,
            title=payload.title,
            description=payload.description,
            status=payload.status,
            target_date=payload.target_date,
            version=1,
            created_at=now,
            updated_at=now,
        )
        self._repo.add_milestone(milestone)
        self._audit.record_user_action(
            action_type="create",
            target_entity_type="milestone",
            target_entity_id=milestone.id,
            target_title=milestone.title,
            after_version=milestone.version,
            before_state=None,
            after_state=_snapshot_milestone(milestone),
        )
        self._session.commit()
        return MilestoneResponse.model_validate(milestone)

    def get_milestone(self, milestone_id: str) -> MilestoneResponse:
        return MilestoneResponse.model_validate(self._require_milestone(milestone_id))

    def list_milestones(
        self,
        *,
        project_id: str | None = None,
        include_archived: bool = False,
        status: str | None = None,
    ) -> list[MilestoneResponse]:
        rows = self._repo.list_milestones(
            project_id=project_id,
            include_archived=include_archived,
            status=status,
        )
        return [MilestoneResponse.model_validate(r) for r in rows]

    def update_milestone(self, milestone_id: str, payload: MilestoneUpdate) -> MilestoneResponse:
        milestone = self._require_milestone(milestone_id)
        before = _snapshot_milestone(milestone)
        updates = payload.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            setattr(milestone, field_name, value)
        milestone.version += 1
        milestone.updated_at = utc_now_iso()

        self._audit.record_user_action(
            action_type="update",
            target_entity_type="milestone",
            target_entity_id=milestone.id,
            target_title=milestone.title,
            after_version=milestone.version,
            before_state=before,
            after_state=_snapshot_milestone(milestone),
        )
        self._session.commit()
        return MilestoneResponse.model_validate(milestone)

    def archive_milestone(self, milestone_id: str) -> MilestoneResponse:
        milestone = self._require_milestone(milestone_id)
        if milestone.archived_at is not None:
            raise ConflictError("Milestone is already archived.", code="already_archived")
        before = _snapshot_milestone(milestone)
        now = utc_now_iso()
        milestone.archived_at = now
        milestone.version += 1
        milestone.updated_at = now
        self._audit.record_user_action(
            action_type="archive",
            target_entity_type="milestone",
            target_entity_id=milestone.id,
            target_title=milestone.title,
            after_version=milestone.version,
            before_state=before,
            after_state=_snapshot_milestone(milestone),
        )
        self._session.commit()
        return MilestoneResponse.model_validate(milestone)

    def unarchive_milestone(self, milestone_id: str) -> MilestoneResponse:
        milestone = self._require_milestone(milestone_id)
        if milestone.archived_at is None:
            raise ConflictError("Milestone is not archived.", code="not_archived")
        before = _snapshot_milestone(milestone)
        milestone.archived_at = None
        milestone.version += 1
        milestone.updated_at = utc_now_iso()
        self._audit.record_user_action(
            action_type="unarchive",
            target_entity_type="milestone",
            target_entity_id=milestone.id,
            target_title=milestone.title,
            after_version=milestone.version,
            before_state=before,
            after_state=_snapshot_milestone(milestone),
        )
        self._session.commit()
        return MilestoneResponse.model_validate(milestone)

    def delete_milestone(self, milestone_id: str) -> None:
        milestone = self._require_milestone(milestone_id)
        task_count = self._repo.count_milestone_tasks(milestone_id)
        if task_count > 0:
            raise ConflictError(
                "Cannot delete milestone while tasks still belong to it.",
                code="has_children",
                details={"task_count": task_count},
            )
        before = _snapshot_milestone(milestone)
        self._repo.delete_milestone(milestone)
        self._audit.record_user_action(
            action_type="delete",
            target_entity_type="milestone",
            target_entity_id=milestone_id,
            target_title=milestone.title,
            after_version=None,
            before_state=before,
            after_state=None,
        )
        self._session.commit()

    def get_milestone_progress(self, milestone_id: str) -> ProgressSummaryResponse:
        self._require_milestone(milestone_id)
        tasks = self._repo.list_tasks(milestone_id=milestone_id, include_archived=False)
        return self._build_progress("milestone", milestone_id, tasks)

    # ------------------------------------------------------------------
    # Tasks
    # ------------------------------------------------------------------
    def create_task(self, payload: TaskCreate) -> TaskResponse:
        resolved_project_id, resolved_milestone_id = self._validate_task_hierarchy(
            project_id=payload.project_id,
            milestone_id=payload.milestone_id,
        )
        now = utc_now_iso()
        task = Task(
            id=generate_uuid7(),
            project_id=resolved_project_id,
            milestone_id=resolved_milestone_id,
            title=payload.title,
            description=payload.description,
            status=payload.status,
            priority=payload.priority,
            scheduled_date=payload.scheduled_date,
            due_date=payload.due_date,
            version=1,
            created_at=now,
            updated_at=now,
        )
        self._repo.add_task(task)
        self._audit.record_user_action(
            action_type="create",
            target_entity_type="task",
            target_entity_id=task.id,
            target_title=task.title,
            after_version=task.version,
            before_state=None,
            after_state=_snapshot_task(task),
        )
        self._session.commit()
        return self._to_task_response(task, [])

    def get_task(self, task_id: str) -> TaskResponse:
        task = self._require_task(task_id)
        blocking = self._repo.get_unfinished_blocking_map([task.id]).get(task.id, [])
        return self._to_task_response(task, blocking)

    def list_tasks(
        self,
        *,
        project_id: str | None = None,
        milestone_id: str | None = None,
        standalone_only: bool = False,
        scheduled_date: str | None = None,
        due_before: str | None = None,
        status: str | None = None,
        include_archived: bool = False,
    ) -> list[TaskResponse]:
        tasks = self._repo.list_tasks(
            project_id=project_id,
            milestone_id=milestone_id,
            standalone_only=standalone_only,
            scheduled_date=scheduled_date,
            due_before=due_before,
            status=status,
            include_archived=include_archived,
        )
        blocking_map = self._repo.get_unfinished_blocking_map([t.id for t in tasks])
        return [self._to_task_response(t, blocking_map.get(t.id, [])) for t in tasks]

    def update_task(self, task_id: str, payload: TaskUpdate) -> TaskResponse:
        task = self._require_task(task_id)
        updates = payload.model_dump(exclude_unset=True)

        next_project_id = updates.get("project_id", task.project_id)
        next_milestone_id = updates.get("milestone_id", task.milestone_id)
        resolved_project_id, resolved_milestone_id = self._validate_task_hierarchy(
            project_id=next_project_id,
            milestone_id=next_milestone_id,
        )

        before = _snapshot_task(task)
        for field_name, value in updates.items():
            if field_name not in ("project_id", "milestone_id"):
                setattr(task, field_name, value)
        task.project_id = resolved_project_id
        task.milestone_id = resolved_milestone_id
        task.version += 1
        task.updated_at = utc_now_iso()

        self._audit.record_user_action(
            action_type="update",
            target_entity_type="task",
            target_entity_id=task.id,
            target_title=task.title,
            after_version=task.version,
            before_state=before,
            after_state=_snapshot_task(task),
        )
        self._session.commit()
        blocking = self._repo.get_unfinished_blocking_map([task.id]).get(task.id, [])
        return self._to_task_response(task, blocking)

    def archive_task(
        self,
        task_id: str,
        *,
        force_unlink_dependencies: bool = False,
    ) -> TaskResponse:
        """Archive a task, enforcing the ADR-0001 confirmation flow when blocking dependents."""
        task = self._require_task(task_id)
        if task.archived_at is not None:
            raise ConflictError("Task is already archived.", code="already_archived")

        dependents = self._repo.list_unfinished_dependent_tasks(task_id)
        if dependents and not force_unlink_dependencies:
            raise ConflictError(
                "Task is a prerequisite for unfinished tasks. Confirm unlinking dependencies.",
                code="task_blocks_dependents",
                details={
                    "dependent_tasks": [
                        {"id": dep_task.id, "title": dep_task.title, "status": dep_task.status}
                        for dep_task in dependents
                    ]
                },
            )

        batch_id = generate_uuid7() if dependents else None
        if dependents:
            for dep_task in dependents:
                edge = self._repo.get_dependency(dep_task.id, task.id)
                if edge is not None:
                    self._repo.delete_dependency(edge)
                    self._audit.record_user_action(
                        action_type="remove_dep",
                        target_entity_type="task_dependency",
                        target_entity_id=dep_task.id,
                        target_title=f"{dep_task.title} -> {task.title}",
                        after_version=None,
                        before_state={
                            "task_id": dep_task.id,
                            "depends_on_task_id": task.id,
                        },
                        after_state=None,
                        batch_id=batch_id,
                    )

        before = _snapshot_task(task)
        now = utc_now_iso()
        task.archived_at = now
        task.version += 1
        task.updated_at = now
        self._audit.record_user_action(
            action_type="archive",
            target_entity_type="task",
            target_entity_id=task.id,
            target_title=task.title,
            after_version=task.version,
            before_state=before,
            after_state=_snapshot_task(task),
            batch_id=batch_id,
        )
        self._session.commit()
        blocking = self._repo.get_unfinished_blocking_map([task.id]).get(task.id, [])
        return self._to_task_response(task, blocking)

    def unarchive_task(self, task_id: str) -> TaskResponse:
        task = self._require_task(task_id)
        if task.archived_at is None:
            raise ConflictError("Task is not archived.", code="not_archived")
        before = _snapshot_task(task)
        task.archived_at = None
        task.version += 1
        task.updated_at = utc_now_iso()
        self._audit.record_user_action(
            action_type="unarchive",
            target_entity_type="task",
            target_entity_id=task.id,
            target_title=task.title,
            after_version=task.version,
            before_state=before,
            after_state=_snapshot_task(task),
        )
        self._session.commit()
        blocking = self._repo.get_unfinished_blocking_map([task.id]).get(task.id, [])
        return self._to_task_response(task, blocking)

    def delete_task(self, task_id: str) -> None:
        task = self._require_task(task_id)
        before = _snapshot_task(task)
        self._repo.delete_task(task)
        self._audit.record_user_action(
            action_type="delete",
            target_entity_type="task",
            target_entity_id=task_id,
            target_title=task.title,
            after_version=None,
            before_state=before,
            after_state=None,
        )
        self._session.commit()

    # ------------------------------------------------------------------
    # Task Dependencies (Strict Blocking DAG)
    # ------------------------------------------------------------------
    def list_task_dependencies(self, task_id: str) -> list[TaskDependencyResponse]:
        self._require_task(task_id)
        rows = self._repo.list_dependencies_for_task(task_id)
        return [TaskDependencyResponse.model_validate(r) for r in rows]

    def add_task_dependency(
        self,
        task_id: str,
        depends_on_task_id: str,
    ) -> TaskDependencyResponse:
        if task_id == depends_on_task_id:
            raise ValidationError("A task cannot depend on itself.")

        task = self._require_task(task_id)
        prereq = self._require_task(depends_on_task_id)

        if self._repo.get_dependency(task_id, depends_on_task_id) is not None:
            raise ConflictError("Dependency already exists.", code="dependency_exists")

        self._ensure_acyclic(task_id=task_id, depends_on_task_id=depends_on_task_id)

        dep = TaskDependency(
            task_id=task_id,
            depends_on_task_id=depends_on_task_id,
            created_at=utc_now_iso(),
        )
        self._repo.add_dependency(dep)
        self._audit.record_user_action(
            action_type="add_dep",
            target_entity_type="task_dependency",
            target_entity_id=task_id,
            target_title=f"{task.title} -> {prereq.title}",
            after_version=None,
            before_state=None,
            after_state={"task_id": task_id, "depends_on_task_id": depends_on_task_id},
        )
        self._session.commit()
        return TaskDependencyResponse.model_validate(dep)

    def remove_task_dependency(self, task_id: str, depends_on_task_id: str) -> None:
        task = self._require_task(task_id)
        prereq = self._require_task(depends_on_task_id)
        dep = self._repo.get_dependency(task_id, depends_on_task_id)
        if dep is None:
            raise NotFoundError("Task dependency not found.")

        self._repo.delete_dependency(dep)
        self._audit.record_user_action(
            action_type="remove_dep",
            target_entity_type="task_dependency",
            target_entity_id=task_id,
            target_title=f"{task.title} -> {prereq.title}",
            after_version=None,
            before_state={"task_id": task_id, "depends_on_task_id": depends_on_task_id},
            after_state=None,
        )
        self._session.commit()

    # ------------------------------------------------------------------
    # Undo Execution Helpers (called by UndoService within active txn)
    # ------------------------------------------------------------------
    def apply_undo(
        self,
        *,
        action_type: str,
        target_entity_type: str,
        target_entity_id: str,
        expected_version: int | None,
        before_state: dict[str, Any] | None,
        after_state: dict[str, Any] | None,
    ) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]:
        """Revert a single planning mutation without committing (caller owns transaction).

        Returns `(new_version, undo_before_state, undo_after_state)`.
        """
        if target_entity_type == "task_dependency":
            return self._undo_dependency(
                action_type=action_type,
                before_state=before_state,
                after_state=after_state,
            )

        if target_entity_type == "goal":
            return self._undo_goal(action_type, target_entity_id, expected_version, before_state)
        if target_entity_type == "project":
            return self._undo_project(action_type, target_entity_id, expected_version, before_state)
        if target_entity_type == "milestone":
            return self._undo_milestone(
                action_type, target_entity_id, expected_version, before_state
            )
        if target_entity_type == "task":
            return self._undo_task(action_type, target_entity_id, expected_version, before_state)

        raise ConflictError(
            f"Unsupported undo target entity type: {target_entity_type}",
            code="undo_not_supported",
        )

    def _undo_goal(
        self,
        action_type: str,
        goal_id: str,
        expected_version: int | None,
        before_state: dict[str, Any] | None,
    ) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]:
        goal = self._repo.get_goal(goal_id)
        if goal is None:
            raise ConflictError("Cannot undo: goal no longer exists.", code="undo_conflict")
        self._assert_version_matches(goal.version, expected_version)
        current_snapshot = _snapshot_goal(goal)

        if action_type == "create":
            if self._repo.count_goal_projects(goal_id) > 0:
                raise ConflictError(
                    "Cannot undo goal creation because projects now depend on it.",
                    code="undo_conflict",
                )
            self._repo.delete_goal(goal)
            return None, current_snapshot, None

        if before_state is None:
            raise ConflictError("Cannot undo: missing before_state snapshot.", code="undo_conflict")
        goal.title = before_state["title"]
        goal.description = before_state["description"]
        goal.status = before_state["status"]
        goal.target_date = before_state["target_date"]
        goal.archived_at = before_state["archived_at"]
        goal.version += 1
        goal.updated_at = utc_now_iso()
        self._session.flush()
        return goal.version, current_snapshot, _snapshot_goal(goal)

    def _undo_project(
        self,
        action_type: str,
        project_id: str,
        expected_version: int | None,
        before_state: dict[str, Any] | None,
    ) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]:
        project = self._repo.get_project(project_id)
        if project is None:
            raise ConflictError("Cannot undo: project no longer exists.", code="undo_conflict")
        self._assert_version_matches(project.version, expected_version)
        current_snapshot = _snapshot_project(project)

        if action_type == "create":
            if (
                self._repo.count_project_milestones(project_id) > 0
                or self._repo.count_project_tasks(project_id) > 0
            ):
                raise ConflictError(
                    "Cannot undo project creation because child milestones/tasks now exist.",
                    code="undo_conflict",
                )
            self._repo.delete_project(project)
            return None, current_snapshot, None

        if before_state is None:
            raise ConflictError("Cannot undo: missing before_state snapshot.", code="undo_conflict")
        prev_goal_id = before_state["goal_id"]
        if prev_goal_id is not None and self._repo.get_goal(prev_goal_id) is None:
            raise ConflictError(
                "Cannot undo: previous parent goal no longer exists.",
                code="undo_conflict",
            )
        project.goal_id = before_state["goal_id"]
        project.title = before_state["title"]
        project.description = before_state["description"]
        project.status = before_state["status"]
        project.priority = before_state["priority"]
        project.archived_at = before_state["archived_at"]
        project.version += 1
        project.updated_at = utc_now_iso()
        self._session.flush()
        return project.version, current_snapshot, _snapshot_project(project)

    def _undo_milestone(
        self,
        action_type: str,
        milestone_id: str,
        expected_version: int | None,
        before_state: dict[str, Any] | None,
    ) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]:
        milestone = self._repo.get_milestone(milestone_id)
        if milestone is None:
            raise ConflictError("Cannot undo: milestone no longer exists.", code="undo_conflict")
        self._assert_version_matches(milestone.version, expected_version)
        current_snapshot = _snapshot_milestone(milestone)

        if action_type == "create":
            if self._repo.count_milestone_tasks(milestone_id) > 0:
                raise ConflictError(
                    "Cannot undo milestone creation because tasks now belong to it.",
                    code="undo_conflict",
                )
            self._repo.delete_milestone(milestone)
            return None, current_snapshot, None

        if before_state is None:
            raise ConflictError("Cannot undo: missing before_state snapshot.", code="undo_conflict")
        milestone.title = before_state["title"]
        milestone.description = before_state["description"]
        milestone.status = before_state["status"]
        milestone.target_date = before_state["target_date"]
        milestone.archived_at = before_state["archived_at"]
        milestone.version += 1
        milestone.updated_at = utc_now_iso()
        self._session.flush()
        return milestone.version, current_snapshot, _snapshot_milestone(milestone)

    def _undo_task(
        self,
        action_type: str,
        task_id: str,
        expected_version: int | None,
        before_state: dict[str, Any] | None,
    ) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]:
        task = self._repo.get_task(task_id)
        if task is None:
            raise ConflictError("Cannot undo: task no longer exists.", code="undo_conflict")
        self._assert_version_matches(task.version, expected_version)
        current_snapshot = _snapshot_task(task)

        if action_type == "create":
            self._repo.delete_task(task)
            return None, current_snapshot, None

        if before_state is None:
            raise ConflictError("Cannot undo: missing before_state snapshot.", code="undo_conflict")

        # Validate parent references still exist before restoring.
        prev_project_id = before_state["project_id"]
        prev_milestone_id = before_state["milestone_id"]
        try:
            self._validate_task_hierarchy(
                project_id=prev_project_id,
                milestone_id=prev_milestone_id,
            )
        except (NotFoundError, ValidationError) as exc:
            raise ConflictError(
                f"Cannot undo task: previous hierarchy target is no longer valid ({exc.message}).",
                code="undo_conflict",
            ) from exc

        task.project_id = prev_project_id
        task.milestone_id = prev_milestone_id
        task.title = before_state["title"]
        task.description = before_state["description"]
        task.status = before_state["status"]
        task.priority = before_state["priority"]
        task.scheduled_date = before_state["scheduled_date"]
        task.due_date = before_state["due_date"]
        task.archived_at = before_state["archived_at"]
        task.version += 1
        task.updated_at = utc_now_iso()
        self._session.flush()
        return task.version, current_snapshot, _snapshot_task(task)

    def _undo_dependency(
        self,
        *,
        action_type: str,
        before_state: dict[str, Any] | None,
        after_state: dict[str, Any] | None,
    ) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]:
        if action_type == "add_dep":
            if after_state is None:
                raise ConflictError("Missing after_state for add_dep undo.", code="undo_conflict")
            dep = self._repo.get_dependency(
                after_state["task_id"],
                after_state["depends_on_task_id"],
            )
            if dep is None:
                raise ConflictError(
                    "Cannot undo add_dep: dependency was already removed.",
                    code="undo_conflict",
                )
            self._repo.delete_dependency(dep)
            return None, after_state, None

        if action_type == "remove_dep":
            if before_state is None:
                raise ConflictError(
                    "Missing before_state for remove_dep undo.",
                    code="undo_conflict",
                )
            tid = before_state["task_id"]
            dep_id = before_state["depends_on_task_id"]
            if self._repo.get_task(tid) is None or self._repo.get_task(dep_id) is None:
                raise ConflictError(
                    "Cannot undo remove_dep: one of the tasks no longer exists.",
                    code="undo_conflict",
                )
            if self._repo.get_dependency(tid, dep_id) is not None:
                raise ConflictError(
                    "Cannot undo remove_dep: dependency already exists.",
                    code="undo_conflict",
                )
            try:
                self._ensure_acyclic(task_id=tid, depends_on_task_id=dep_id)
            except ValidationError as exc:
                raise ConflictError(
                    "Cannot undo remove_dep: restoring edge would introduce a cycle.",
                    code="undo_conflict",
                ) from exc
            self._repo.add_dependency(
                TaskDependency(task_id=tid, depends_on_task_id=dep_id, created_at=utc_now_iso())
            )
            return None, None, before_state

        raise ConflictError(
            f"Unsupported dependency undo action: {action_type}",
            code="undo_not_supported",
        )

    # ------------------------------------------------------------------
    # Internal helpers & invariant guards
    # ------------------------------------------------------------------
    def _require_goal(self, goal_id: str) -> Goal:
        goal = self._repo.get_goal(goal_id)
        if goal is None:
            raise NotFoundError(f"Goal '{goal_id}' not found.")
        return goal

    def _require_project(self, project_id: str) -> Project:
        project = self._repo.get_project(project_id)
        if project is None:
            raise NotFoundError(f"Project '{project_id}' not found.")
        return project

    def _require_milestone(self, milestone_id: str) -> Milestone:
        milestone = self._repo.get_milestone(milestone_id)
        if milestone is None:
            raise NotFoundError(f"Milestone '{milestone_id}' not found.")
        return milestone

    def _require_task(self, task_id: str) -> Task:
        task = self._repo.get_task(task_id)
        if task is None:
            raise NotFoundError(f"Task '{task_id}' not found.")
        return task

    def _validate_task_hierarchy(
        self,
        *,
        project_id: str | None,
        milestone_id: str | None,
    ) -> tuple[str | None, str | None]:
        """Enforce ADR-0001 task hierarchy invariants before persistence."""
        if milestone_id is not None:
            milestone = self._require_milestone(milestone_id)
            if project_id is None:
                project_id = milestone.project_id
            elif project_id != milestone.project_id:
                raise ValidationError(
                    "Milestone does not belong to the specified project.",
                    details={
                        "project_id": project_id,
                        "milestone_id": milestone_id,
                        "milestone_project_id": milestone.project_id,
                    },
                )
        if project_id is not None:
            self._require_project(project_id)
        return project_id, milestone_id

    def _ensure_acyclic(self, *, task_id: str, depends_on_task_id: str) -> None:
        """Verify adding `task_id -> depends_on_task_id` creates no cycle via BFS."""
        adjacency: dict[str, list[str]] = {}
        for src, dst in self._repo.list_all_dependency_edges():
            adjacency.setdefault(src, []).append(dst)

        visited: set[str] = set()
        queue: deque[str] = deque([depends_on_task_id])
        while queue:
            current = queue.popleft()
            if current == task_id:
                raise ValidationError(
                    "Adding this dependency would create a circular dependency cycle.",
                    details={"task_id": task_id, "depends_on_task_id": depends_on_task_id},
                )
            if current in visited:
                continue
            visited.add(current)
            for nxt in adjacency.get(current, []):
                if nxt not in visited:
                    queue.append(nxt)

    @staticmethod
    def _assert_version_matches(current_version: int, expected_version: int | None) -> None:
        if expected_version is None or current_version != expected_version:
            raise ConflictError(
                "Entity has been modified since this action and cannot be safely undone.",
                code="undo_version_conflict",
                details={
                    "current_version": current_version,
                    "expected_version": expected_version,
                },
            )

    @staticmethod
    def _to_task_response(task: Task, blocking_ids: list[str]) -> TaskResponse:
        return TaskResponse(
            id=task.id,
            project_id=task.project_id,
            milestone_id=task.milestone_id,
            title=task.title,
            description=task.description,
            status=task.status,
            priority=task.priority,
            scheduled_date=task.scheduled_date,
            due_date=task.due_date,
            version=task.version,
            archived_at=task.archived_at,
            created_at=task.created_at,
            updated_at=task.updated_at,
            is_standalone=task.project_id is None,
            is_blocked_by_dependencies=len(blocking_ids) > 0,
            blocking_task_ids=blocking_ids,
        )

    def _build_progress(
        self,
        entity_type: str,
        entity_id: str,
        tasks: list[Task],
    ) -> ProgressSummaryResponse:
        active_tasks = [t for t in tasks if t.status != "cancelled"]
        total = len(active_tasks)
        completed = sum(1 for t in active_tasks if t.status == "done")
        in_progress = sum(1 for t in active_tasks if t.status == "in_progress")
        blocking_map = self._repo.get_unfinished_blocking_map([t.id for t in active_tasks])
        blocked = sum(
            1
            for t in active_tasks
            if t.status != "done" and (t.status == "blocked" or len(blocking_map.get(t.id, [])) > 0)
        )
        ratio = round(completed / total, 4) if total > 0 else 0.0
        return ProgressSummaryResponse(
            entity_type=entity_type,
            entity_id=entity_id,
            total_tasks=total,
            completed_tasks=completed,
            in_progress_tasks=in_progress,
            blocked_tasks=blocked,
            completion_ratio=ratio,
        )
