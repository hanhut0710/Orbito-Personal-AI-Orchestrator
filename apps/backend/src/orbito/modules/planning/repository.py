"""Persistence repository for goals, projects, milestones, tasks, and dependencies."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbito.modules.planning.models import Goal, Milestone, Project, Task, TaskDependency


class PlanningRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # --- Goals ---
    def add_goal(self, goal: Goal) -> Goal:
        self._session.add(goal)
        self._session.flush()
        return goal

    def get_goal(self, goal_id: str) -> Goal | None:
        return self._session.get(Goal, goal_id)

    def list_goals(
        self,
        *,
        include_archived: bool = False,
        status: str | None = None,
    ) -> list[Goal]:
        stmt = select(Goal)
        if not include_archived:
            stmt = stmt.where(Goal.archived_at.is_(None))
        if status is not None:
            stmt = stmt.where(Goal.status == status)
        stmt = stmt.order_by(Goal.created_at.desc(), Goal.id.desc())
        return list(self._session.scalars(stmt).all())

    def count_goal_projects(self, goal_id: str) -> int:
        stmt = select(func.count()).select_from(Project).where(Project.goal_id == goal_id)
        return int(self._session.scalar(stmt) or 0)

    def delete_goal(self, goal: Goal) -> None:
        self._session.delete(goal)
        self._session.flush()

    # --- Projects ---
    def add_project(self, project: Project) -> Project:
        self._session.add(project)
        self._session.flush()
        return project

    def get_project(self, project_id: str) -> Project | None:
        return self._session.get(Project, project_id)

    def list_projects(
        self,
        *,
        goal_id: str | None = None,
        include_archived: bool = False,
        status: str | None = None,
    ) -> list[Project]:
        stmt = select(Project)
        if goal_id is not None:
            stmt = stmt.where(Project.goal_id == goal_id)
        if not include_archived:
            stmt = stmt.where(Project.archived_at.is_(None))
        if status is not None:
            stmt = stmt.where(Project.status == status)
        stmt = stmt.order_by(Project.created_at.desc(), Project.id.desc())
        return list(self._session.scalars(stmt).all())

    def count_project_milestones(self, project_id: str) -> int:
        stmt = select(func.count()).select_from(Milestone).where(Milestone.project_id == project_id)
        return int(self._session.scalar(stmt) or 0)

    def count_project_tasks(self, project_id: str) -> int:
        stmt = select(func.count()).select_from(Task).where(Task.project_id == project_id)
        return int(self._session.scalar(stmt) or 0)

    def delete_project(self, project: Project) -> None:
        self._session.delete(project)
        self._session.flush()

    # --- Milestones ---
    def add_milestone(self, milestone: Milestone) -> Milestone:
        self._session.add(milestone)
        self._session.flush()
        return milestone

    def get_milestone(self, milestone_id: str) -> Milestone | None:
        return self._session.get(Milestone, milestone_id)

    def list_milestones(
        self,
        *,
        project_id: str | None = None,
        include_archived: bool = False,
        status: str | None = None,
    ) -> list[Milestone]:
        stmt = select(Milestone)
        if project_id is not None:
            stmt = stmt.where(Milestone.project_id == project_id)
        if not include_archived:
            stmt = stmt.where(Milestone.archived_at.is_(None))
        if status is not None:
            stmt = stmt.where(Milestone.status == status)
        stmt = stmt.order_by(Milestone.created_at.desc(), Milestone.id.desc())
        return list(self._session.scalars(stmt).all())

    def count_milestone_tasks(self, milestone_id: str) -> int:
        stmt = select(func.count()).select_from(Task).where(Task.milestone_id == milestone_id)
        return int(self._session.scalar(stmt) or 0)

    def delete_milestone(self, milestone: Milestone) -> None:
        self._session.delete(milestone)
        self._session.flush()

    # --- Tasks ---
    def add_task(self, task: Task) -> Task:
        self._session.add(task)
        self._session.flush()
        return task

    def get_task(self, task_id: str) -> Task | None:
        return self._session.get(Task, task_id)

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
    ) -> list[Task]:
        stmt = select(Task)
        if standalone_only:
            stmt = stmt.where(Task.project_id.is_(None))
        elif project_id is not None:
            stmt = stmt.where(Task.project_id == project_id)
        if milestone_id is not None:
            stmt = stmt.where(Task.milestone_id == milestone_id)
        if scheduled_date is not None:
            stmt = stmt.where(Task.scheduled_date == scheduled_date)
        if due_before is not None:
            stmt = stmt.where(Task.due_date.is_not(None), Task.due_date <= due_before)
        if status is not None:
            stmt = stmt.where(Task.status == status)
        if not include_archived:
            stmt = stmt.where(Task.archived_at.is_(None))
        stmt = stmt.order_by(Task.created_at.desc(), Task.id.desc())
        return list(self._session.scalars(stmt).all())

    def list_active_tasks_for_goal(self, goal_id: str) -> list[Task]:
        stmt = (
            select(Task)
            .join(Project, Task.project_id == Project.id)
            .where(
                Project.goal_id == goal_id,
                Project.archived_at.is_(None),
                Task.archived_at.is_(None),
            )
        )
        return list(self._session.scalars(stmt).all())

    def delete_task(self, task: Task) -> None:
        self._session.delete(task)
        self._session.flush()

    # --- Task Dependencies (DAG) ---
    def get_dependency(self, task_id: str, depends_on_task_id: str) -> TaskDependency | None:
        return self._session.get(TaskDependency, (task_id, depends_on_task_id))

    def add_dependency(self, dep: TaskDependency) -> TaskDependency:
        self._session.add(dep)
        self._session.flush()
        return dep

    def delete_dependency(self, dep: TaskDependency) -> None:
        self._session.delete(dep)
        self._session.flush()

    def list_dependencies_for_task(self, task_id: str) -> list[TaskDependency]:
        stmt = (
            select(TaskDependency)
            .where(TaskDependency.task_id == task_id)
            .order_by(TaskDependency.created_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def list_all_dependency_edges(self) -> list[tuple[str, str]]:
        """Return all `(task_id, depends_on_task_id)` edges for BFS/DFS cycle detection."""
        stmt = select(TaskDependency.task_id, TaskDependency.depends_on_task_id)
        return [(row[0], row[1]) for row in self._session.execute(stmt).all()]

    def get_unfinished_blocking_map(self, task_ids: list[str]) -> dict[str, list[str]]:
        """Return `{task_id: [unfinished_prereq_ids...]}` in a single SQL query."""
        if not task_ids:
            return {}
        stmt = (
            select(TaskDependency.task_id, TaskDependency.depends_on_task_id)
            .join(Task, Task.id == TaskDependency.depends_on_task_id)
            .where(
                TaskDependency.task_id.in_(task_ids),
                Task.status != "done",
                Task.archived_at.is_(None),
            )
        )
        result: dict[str, list[str]] = {tid: [] for tid in task_ids}
        for tid, dep_id in self._session.execute(stmt).all():
            result[tid].append(dep_id)
        return result

    def list_unfinished_dependent_tasks(self, prerequisite_task_id: str) -> list[Task]:
        """Return non-archived, non-done tasks that depend on `prerequisite_task_id`."""
        stmt = (
            select(Task)
            .join(TaskDependency, Task.id == TaskDependency.task_id)
            .where(
                TaskDependency.depends_on_task_id == prerequisite_task_id,
                Task.status != "done",
                Task.archived_at.is_(None),
            )
        )
        return list(self._session.scalars(stmt).all())
