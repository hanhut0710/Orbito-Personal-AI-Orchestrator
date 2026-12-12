"""Pydantic DTO schemas for the planning module (Goals, Projects, Milestones, Tasks, DAG)."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

HierarchyStatus = Literal["planned", "active", "paused", "completed", "cancelled"]
TaskStatus = Literal["todo", "in_progress", "blocked", "done", "cancelled"]
Priority = Literal["low", "medium", "high", "urgent"]

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_iso_date(value: str | None) -> str | None:
    if value is None:
        return None
    if not _ISO_DATE_RE.match(value):
        raise ValueError("Date must use YYYY-MM-DD format.")
    date.fromisoformat(value)
    return value


def _validate_title(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        raise ValueError("Title must not be empty or whitespace.")
    return stripped


# --- Goals ---


class GoalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    status: HierarchyStatus = "planned"
    target_date: str | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str) -> str:
        result = _validate_title(v)
        assert result is not None
        return result

    @field_validator("target_date")
    @classmethod
    def _clean_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v)


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    status: HierarchyStatus | None = None
    target_date: str | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str | None) -> str | None:
        return _validate_title(v)

    @field_validator("target_date")
    @classmethod
    def _clean_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v)


class GoalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str | None
    status: HierarchyStatus
    target_date: str | None
    version: int
    archived_at: str | None
    created_at: str
    updated_at: str


# --- Projects ---


class ProjectCreate(BaseModel):
    goal_id: str | None = None
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    status: HierarchyStatus = "planned"
    priority: Priority = "medium"

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str) -> str:
        result = _validate_title(v)
        assert result is not None
        return result


class ProjectUpdate(BaseModel):
    goal_id: str | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    status: HierarchyStatus | None = None
    priority: Priority | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str | None) -> str | None:
        return _validate_title(v)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    goal_id: str | None
    title: str
    description: str | None
    status: HierarchyStatus
    priority: Priority
    version: int
    archived_at: str | None
    created_at: str
    updated_at: str


# --- Milestones ---


class MilestoneCreate(BaseModel):
    project_id: str
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    status: HierarchyStatus = "planned"
    target_date: str | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str) -> str:
        result = _validate_title(v)
        assert result is not None
        return result

    @field_validator("target_date")
    @classmethod
    def _clean_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v)


class MilestoneUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    status: HierarchyStatus | None = None
    target_date: str | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str | None) -> str | None:
        return _validate_title(v)

    @field_validator("target_date")
    @classmethod
    def _clean_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v)


class MilestoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    title: str
    description: str | None
    status: HierarchyStatus
    target_date: str | None
    version: int
    archived_at: str | None
    created_at: str
    updated_at: str


# --- Tasks & Dependencies ---


class TaskCreate(BaseModel):
    project_id: str | None = None
    milestone_id: str | None = None
    title: str = Field(min_length=1, max_length=300)
    description: str | None = None
    status: TaskStatus = "todo"
    priority: Priority = "medium"
    scheduled_date: str | None = None
    due_date: str | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str) -> str:
        result = _validate_title(v)
        assert result is not None
        return result

    @field_validator("scheduled_date", "due_date")
    @classmethod
    def _clean_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v)


class TaskUpdate(BaseModel):
    project_id: str | None = None
    milestone_id: str | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    status: TaskStatus | None = None
    priority: Priority | None = None
    scheduled_date: str | None = None
    due_date: str | None = None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, v: str | None) -> str | None:
        return _validate_title(v)

    @field_validator("scheduled_date", "due_date")
    @classmethod
    def _clean_date(cls, v: str | None) -> str | None:
        return _validate_iso_date(v)


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str | None
    milestone_id: str | None
    title: str
    description: str | None
    status: TaskStatus
    priority: Priority
    scheduled_date: str | None
    due_date: str | None
    version: int
    archived_at: str | None
    created_at: str
    updated_at: str
    is_standalone: bool
    is_blocked_by_dependencies: bool
    blocking_task_ids: list[str]


class TaskArchiveRequest(BaseModel):
    force_unlink_dependencies: bool = False


class TaskDependencyCreate(BaseModel):
    depends_on_task_id: str


class TaskDependencyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: str
    depends_on_task_id: str
    created_at: str


class ProgressSummaryResponse(BaseModel):
    """Task completion rollup for a goal, project, or milestone."""

    entity_type: Literal["goal", "project", "milestone"]
    entity_id: str
    total_tasks: int
    completed_tasks: int
    in_progress_tasks: int
    blocked_tasks: int
    completion_ratio: float
