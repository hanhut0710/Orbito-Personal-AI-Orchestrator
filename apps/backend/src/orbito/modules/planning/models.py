"""SQLAlchemy 2 ORM models for the planning module (ADR-0001)."""

from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from orbito.shared.clock import utc_now_iso
from orbito.shared.database import Base
from orbito.shared.ids import generate_uuid7

HIERARCHY_STATUSES = "('planned', 'active', 'paused', 'completed', 'cancelled')"
TASK_STATUSES = "('todo', 'in_progress', 'blocked', 'done', 'cancelled')"
PRIORITIES = "('low', 'medium', 'high', 'urgent')"


class Goal(Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint(f"status IN {HIERARCHY_STATUSES}", name="status_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planned")
    target_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    archived_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(f"status IN {HIERARCHY_STATUSES}", name="status_valid"),
        CheckConstraint(f"priority IN {PRIORITIES}", name="priority_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_projects_goal_archived_status", "goal_id", "archived_at", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    goal_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("goals.id", ondelete="RESTRICT"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planned")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    archived_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)


class Milestone(Base):
    __tablename__ = "milestones"
    __table_args__ = (
        UniqueConstraint("id", "project_id", name="uq_milestones_id_project_id"),
        CheckConstraint(f"status IN {HIERARCHY_STATUSES}", name="status_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_milestones_project_archived_status", "project_id", "archived_at", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planned")
    target_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    archived_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)


class Task(Base):
    """Actionable work item supporting standalone, project-level, and milestone-level modes.

    Composite FK `(milestone_id, project_id) -> milestones(id, project_id)` guarantees at the
    SQLite level that a task can never point to a milestone belonging to a different project.
    """

    __tablename__ = "tasks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["milestone_id", "project_id"],
            ["milestones.id", "milestones.project_id"],
            name="fk_tasks_milestone_project",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "milestone_id IS NULL OR project_id IS NOT NULL",
            name="milestone_requires_project",
        ),
        CheckConstraint(f"status IN {TASK_STATUSES}", name="status_valid"),
        CheckConstraint(f"priority IN {PRIORITIES}", name="priority_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_tasks_project_archived_status", "project_id", "archived_at", "status"),
        Index("ix_tasks_scheduled_date", "scheduled_date"),
        Index("ix_tasks_due_date", "due_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    project_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=True,
    )
    milestone_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="todo")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    scheduled_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    due_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    archived_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)


class TaskDependency(Base):
    """Directed Finish-to-Start dependency (`task_id` depends on `depends_on_task_id`)."""

    __tablename__ = "task_dependencies"
    __table_args__ = (
        CheckConstraint("task_id != depends_on_task_id", name="no_self_dependency"),
        Index("ix_task_dependencies_depends_on_task_id", "depends_on_task_id"),
    )

    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        primary_key=True,
    )
    depends_on_task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
