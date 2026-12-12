"""FastAPI REST router for goals, projects, milestones, tasks, and dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from orbito.modules.planning.schemas import (
    GoalCreate,
    GoalResponse,
    GoalUpdate,
    HierarchyStatus,
    MilestoneCreate,
    MilestoneResponse,
    MilestoneUpdate,
    ProgressSummaryResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    TaskArchiveRequest,
    TaskCreate,
    TaskDependencyCreate,
    TaskDependencyResponse,
    TaskResponse,
    TaskStatus,
    TaskUpdate,
)
from orbito.modules.planning.service import PlanningService
from orbito.shared.dependencies import DbSession

router = APIRouter(prefix="/api/v1", tags=["planning"])


# --- Goals ---


@router.post("/goals", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(payload: GoalCreate, session: DbSession) -> GoalResponse:
    return PlanningService(session).create_goal(payload)


@router.get("/goals", response_model=list[GoalResponse])
def list_goals(
    session: DbSession,
    include_archived: Annotated[bool, Query()] = False,
    goal_status: Annotated[HierarchyStatus | None, Query(alias="status")] = None,
) -> list[GoalResponse]:
    return PlanningService(session).list_goals(
        include_archived=include_archived,
        status=goal_status,
    )


@router.get("/goals/{goal_id}", response_model=GoalResponse)
def get_goal(goal_id: str, session: DbSession) -> GoalResponse:
    return PlanningService(session).get_goal(goal_id)


@router.patch("/goals/{goal_id}", response_model=GoalResponse)
def update_goal(goal_id: str, payload: GoalUpdate, session: DbSession) -> GoalResponse:
    return PlanningService(session).update_goal(goal_id, payload)


@router.post("/goals/{goal_id}/archive", response_model=GoalResponse)
def archive_goal(goal_id: str, session: DbSession) -> GoalResponse:
    return PlanningService(session).archive_goal(goal_id)


@router.post("/goals/{goal_id}/unarchive", response_model=GoalResponse)
def unarchive_goal(goal_id: str, session: DbSession) -> GoalResponse:
    return PlanningService(session).unarchive_goal(goal_id)


@router.delete("/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: str, session: DbSession) -> Response:
    PlanningService(session).delete_goal(goal_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/goals/{goal_id}/progress", response_model=ProgressSummaryResponse)
def get_goal_progress(goal_id: str, session: DbSession) -> ProgressSummaryResponse:
    return PlanningService(session).get_goal_progress(goal_id)


# --- Projects ---


@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, session: DbSession) -> ProjectResponse:
    return PlanningService(session).create_project(payload)


@router.get("/projects", response_model=list[ProjectResponse])
def list_projects(
    session: DbSession,
    goal_id: Annotated[str | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
    project_status: Annotated[HierarchyStatus | None, Query(alias="status")] = None,
) -> list[ProjectResponse]:
    return PlanningService(session).list_projects(
        goal_id=goal_id,
        include_archived=include_archived,
        status=project_status,
    )


@router.get("/projects/{project_id}", response_model=ProjectResponse)
def get_project(project_id: str, session: DbSession) -> ProjectResponse:
    return PlanningService(session).get_project(project_id)


@router.patch("/projects/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    session: DbSession,
) -> ProjectResponse:
    return PlanningService(session).update_project(project_id, payload)


@router.post("/projects/{project_id}/archive", response_model=ProjectResponse)
def archive_project(project_id: str, session: DbSession) -> ProjectResponse:
    return PlanningService(session).archive_project(project_id)


@router.post("/projects/{project_id}/unarchive", response_model=ProjectResponse)
def unarchive_project(project_id: str, session: DbSession) -> ProjectResponse:
    return PlanningService(session).unarchive_project(project_id)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, session: DbSession) -> Response:
    PlanningService(session).delete_project(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/projects/{project_id}/progress", response_model=ProgressSummaryResponse)
def get_project_progress(project_id: str, session: DbSession) -> ProgressSummaryResponse:
    return PlanningService(session).get_project_progress(project_id)


# --- Milestones ---


@router.post("/milestones", response_model=MilestoneResponse, status_code=status.HTTP_201_CREATED)
def create_milestone(payload: MilestoneCreate, session: DbSession) -> MilestoneResponse:
    return PlanningService(session).create_milestone(payload)


@router.get("/milestones", response_model=list[MilestoneResponse])
def list_milestones(
    session: DbSession,
    project_id: Annotated[str | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
    milestone_status: Annotated[HierarchyStatus | None, Query(alias="status")] = None,
) -> list[MilestoneResponse]:
    return PlanningService(session).list_milestones(
        project_id=project_id,
        include_archived=include_archived,
        status=milestone_status,
    )


@router.get("/milestones/{milestone_id}", response_model=MilestoneResponse)
def get_milestone(milestone_id: str, session: DbSession) -> MilestoneResponse:
    return PlanningService(session).get_milestone(milestone_id)


@router.patch("/milestones/{milestone_id}", response_model=MilestoneResponse)
def update_milestone(
    milestone_id: str,
    payload: MilestoneUpdate,
    session: DbSession,
) -> MilestoneResponse:
    return PlanningService(session).update_milestone(milestone_id, payload)


@router.post("/milestones/{milestone_id}/archive", response_model=MilestoneResponse)
def archive_milestone(milestone_id: str, session: DbSession) -> MilestoneResponse:
    return PlanningService(session).archive_milestone(milestone_id)


@router.post("/milestones/{milestone_id}/unarchive", response_model=MilestoneResponse)
def unarchive_milestone(milestone_id: str, session: DbSession) -> MilestoneResponse:
    return PlanningService(session).unarchive_milestone(milestone_id)


@router.delete("/milestones/{milestone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_milestone(milestone_id: str, session: DbSession) -> Response:
    PlanningService(session).delete_milestone(milestone_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/milestones/{milestone_id}/progress", response_model=ProgressSummaryResponse)
def get_milestone_progress(milestone_id: str, session: DbSession) -> ProgressSummaryResponse:
    return PlanningService(session).get_milestone_progress(milestone_id)


# --- Tasks & Dependencies ---


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, session: DbSession) -> TaskResponse:
    return PlanningService(session).create_task(payload)


@router.get("/tasks", response_model=list[TaskResponse])
def list_tasks(
    session: DbSession,
    project_id: Annotated[str | None, Query()] = None,
    milestone_id: Annotated[str | None, Query()] = None,
    standalone_only: Annotated[bool, Query()] = False,
    scheduled_date: Annotated[str | None, Query()] = None,
    due_before: Annotated[str | None, Query()] = None,
    task_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
    include_archived: Annotated[bool, Query()] = False,
) -> list[TaskResponse]:
    return PlanningService(session).list_tasks(
        project_id=project_id,
        milestone_id=milestone_id,
        standalone_only=standalone_only,
        scheduled_date=scheduled_date,
        due_before=due_before,
        status=task_status,
        include_archived=include_archived,
    )


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: str, session: DbSession) -> TaskResponse:
    return PlanningService(session).get_task(task_id)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task(task_id: str, payload: TaskUpdate, session: DbSession) -> TaskResponse:
    return PlanningService(session).update_task(task_id, payload)


@router.post("/tasks/{task_id}/archive", response_model=TaskResponse)
def archive_task(
    task_id: str,
    session: DbSession,
    payload: TaskArchiveRequest | None = None,
) -> TaskResponse:
    force_unlink = payload.force_unlink_dependencies if payload is not None else False
    return PlanningService(session).archive_task(
        task_id,
        force_unlink_dependencies=force_unlink,
    )


@router.post("/tasks/{task_id}/unarchive", response_model=TaskResponse)
def unarchive_task(task_id: str, session: DbSession) -> TaskResponse:
    return PlanningService(session).unarchive_task(task_id)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: str, session: DbSession) -> Response:
    PlanningService(session).delete_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/tasks/{task_id}/dependencies", response_model=list[TaskDependencyResponse])
def list_task_dependencies(task_id: str, session: DbSession) -> list[TaskDependencyResponse]:
    return PlanningService(session).list_task_dependencies(task_id)


@router.post(
    "/tasks/{task_id}/dependencies",
    response_model=TaskDependencyResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_task_dependency(
    task_id: str,
    payload: TaskDependencyCreate,
    session: DbSession,
) -> TaskDependencyResponse:
    return PlanningService(session).add_task_dependency(task_id, payload.depends_on_task_id)


@router.delete(
    "/tasks/{task_id}/dependencies/{depends_on_task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_task_dependency(
    task_id: str,
    depends_on_task_id: str,
    session: DbSession,
) -> Response:
    PlanningService(session).remove_task_dependency(task_id, depends_on_task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
