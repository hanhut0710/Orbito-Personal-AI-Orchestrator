"""Initial MVP schema: 11 domain tables + SQLite FTS5 for memories (ADR-0001).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-12
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HIERARCHY_STATUSES = "('planned', 'active', 'paused', 'completed', 'cancelled')"
TASK_STATUSES = "('todo', 'in_progress', 'blocked', 'done', 'cancelled')"
PRIORITIES = "('low', 'medium', 'high', 'urgent')"


def upgrade() -> None:
    # 1. goals
    op.create_table(
        "goals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("target_date", sa.String(length=10), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(f"status IN {HIERARCHY_STATUSES}", name="ck_goals_status_valid"),
        sa.CheckConstraint("version >= 1", name="ck_goals_version_positive"),
        sa.PrimaryKeyConstraint("id", name="pk_goals"),
    )

    # 2. projects
    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("goal_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(f"status IN {HIERARCHY_STATUSES}", name="ck_projects_status_valid"),
        sa.CheckConstraint(f"priority IN {PRIORITIES}", name="ck_projects_priority_valid"),
        sa.CheckConstraint("version >= 1", name="ck_projects_version_positive"),
        sa.ForeignKeyConstraint(
            ["goal_id"],
            ["goals.id"],
            name="fk_projects_goal_id_goals",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
    )
    op.create_index(
        "ix_projects_goal_archived_status",
        "projects",
        ["goal_id", "archived_at", "status"],
    )

    # 3. milestones
    op.create_table(
        "milestones",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("target_date", sa.String(length=10), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(f"status IN {HIERARCHY_STATUSES}", name="ck_milestones_status_valid"),
        sa.CheckConstraint("version >= 1", name="ck_milestones_version_positive"),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_milestones_project_id_projects",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_milestones"),
        sa.UniqueConstraint("id", "project_id", name="uq_milestones_id_project_id"),
    )
    op.create_index(
        "ix_milestones_project_archived_status",
        "milestones",
        ["project_id", "archived_at", "status"],
    )

    # 4. tasks (with Composite FK to milestones(id, project_id))
    op.create_table(
        "tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("milestone_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("scheduled_date", sa.String(length=10), nullable=True),
        sa.Column("due_date", sa.String(length=10), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "milestone_id IS NULL OR project_id IS NOT NULL",
            name="ck_tasks_milestone_requires_project",
        ),
        sa.CheckConstraint(f"status IN {TASK_STATUSES}", name="ck_tasks_status_valid"),
        sa.CheckConstraint(f"priority IN {PRIORITIES}", name="ck_tasks_priority_valid"),
        sa.CheckConstraint("version >= 1", name="ck_tasks_version_positive"),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_tasks_project_id_projects",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["milestone_id", "project_id"],
            ["milestones.id", "milestones.project_id"],
            name="fk_tasks_milestone_project",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tasks"),
    )
    op.create_index(
        "ix_tasks_project_archived_status",
        "tasks",
        ["project_id", "archived_at", "status"],
    )
    op.create_index("ix_tasks_scheduled_date", "tasks", ["scheduled_date"])
    op.create_index("ix_tasks_due_date", "tasks", ["due_date"])

    # 5. task_dependencies
    op.create_table(
        "task_dependencies",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("depends_on_task_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "task_id != depends_on_task_id",
            name="ck_task_dependencies_no_self_dependency",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name="fk_task_dependencies_task_id_tasks",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["depends_on_task_id"],
            ["tasks.id"],
            name="fk_task_dependencies_depends_on_task_id_tasks",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "depends_on_task_id", name="pk_task_dependencies"),
    )
    op.create_index(
        "ix_task_dependencies_depends_on_task_id",
        "task_dependencies",
        ["depends_on_task_id"],
    )

    # 6. user_preferences (singleton)
    op.create_table(
        "user_preferences",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ollama_base_url", sa.Text(), nullable=False),
        sa.Column("ollama_model", sa.Text(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("work_day_start", sa.String(length=5), nullable=False),
        sa.Column("work_day_end", sa.String(length=5), nullable=False),
        sa.Column("default_approval_mode", sa.String(length=20), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_user_preferences_singleton_row"),
        sa.CheckConstraint(
            "default_approval_mode IN ('always_ask', 'auto_tier1')",
            name="ck_user_preferences_approval_mode_valid",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_preferences"),
    )

    # 7. conversations (Exclusive Arc to goal_id OR project_id)
    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("goal_id", sa.String(length=36), nullable=True),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("summary_updated_at", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "NOT (goal_id IS NOT NULL AND project_id IS NOT NULL)",
            name="ck_conversations_exclusive_context_arc",
        ),
        sa.ForeignKeyConstraint(
            ["goal_id"],
            ["goals.id"],
            name="fk_conversations_goal_id_goals",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_conversations_project_id_projects",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_conversations"),
    )
    op.create_index("ix_conversations_goal_id", "conversations", ["goal_id"])
    op.create_index("ix_conversations_project_id", "conversations", ["project_id"])

    # 8. conversation_messages
    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("proposal_group_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "role IN ('user', 'assistant', 'system')",
            name="ck_conversation_messages_role_valid",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_conversation_messages_conversation_id_conversations",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_conversation_messages"),
    )
    op.create_index(
        "ix_conversation_messages_conv_created",
        "conversation_messages",
        ["conversation_id", "created_at"],
    )

    # 9. memories + SQLite FTS5 virtual table & sync triggers (ADR-0004)
    op.create_table(
        "memories",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("source_conversation_id", sa.String(length=36), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("memory_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("archived_at", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "memory_type IN ('preference', 'constraint', 'fact', 'project_note')",
            name="ck_memories_memory_type_valid",
        ),
        sa.CheckConstraint(
            "status IN ('pending_review', 'active', 'rejected')",
            name="ck_memories_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_memories_project_id_projects",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_conversation_id"],
            ["conversations.id"],
            name="fk_memories_source_conversation_id_conversations",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_memories"),
    )
    op.create_index(
        "ix_memories_project_status_archived",
        "memories",
        ["project_id", "status", "archived_at"],
    )

    op.execute(
        """
        CREATE VIRTUAL TABLE memories_fts USING fts5(
            content,
            content='memories',
            content_rowid='rowid'
        )
        """
    )
    op.execute(
        """
        CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts(rowid, content) VALUES (new.rowid, new.content);
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content)
            VALUES ('delete', old.rowid, old.content);
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER memories_au AFTER UPDATE OF content ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, content)
            VALUES ('delete', old.rowid, old.content);
            INSERT INTO memories_fts(rowid, content) VALUES (new.rowid, new.content);
        END
        """
    )

    # 10. user_action_logs
    op.create_table(
        "user_action_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("batch_id", sa.String(length=36), nullable=True),
        sa.Column("action_type", sa.String(length=20), nullable=False),
        sa.Column("target_entity_type", sa.String(length=32), nullable=False),
        sa.Column("target_entity_id", sa.String(length=36), nullable=False),
        sa.Column("target_title", sa.Text(), nullable=True),
        sa.Column("after_version", sa.Integer(), nullable=True),
        sa.Column("before_state_json", sa.Text(), nullable=True),
        sa.Column("after_state_json", sa.Text(), nullable=True),
        sa.Column("undone_at", sa.Text(), nullable=True),
        sa.Column("undo_of_log_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "action_type IN ('create', 'update', 'archive', 'unarchive', "
            "'delete', 'add_dep', 'remove_dep', 'undo')",
            name="ck_user_action_logs_action_type_valid",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_action_logs"),
    )
    op.create_index(
        "ix_user_action_logs_target",
        "user_action_logs",
        ["target_entity_type", "target_entity_id"],
    )
    op.create_index("ix_user_action_logs_batch_id", "user_action_logs", ["batch_id"])

    # 11. agent_action_logs
    op.create_table(
        "agent_action_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("proposal_group_id", sa.String(length=36), nullable=False),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("action_type", sa.String(length=20), nullable=False),
        sa.Column("risk_level", sa.String(length=10), nullable=False),
        sa.Column("approval_status", sa.String(length=20), nullable=False),
        sa.Column("target_entity_type", sa.String(length=32), nullable=False),
        sa.Column("target_entity_id", sa.String(length=36), nullable=True),
        sa.Column("target_title", sa.Text(), nullable=True),
        sa.Column("after_version", sa.Integer(), nullable=True),
        sa.Column("request_payload_json", sa.Text(), nullable=False),
        sa.Column("before_state_json", sa.Text(), nullable=True),
        sa.Column("after_state_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.Text(), nullable=True),
        sa.Column("executed_at", sa.Text(), nullable=True),
        sa.Column("undone_at", sa.Text(), nullable=True),
        sa.Column("undo_of_log_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "risk_level IN ('tier0', 'tier1', 'tier2')",
            name="ck_agent_action_logs_risk_level_valid",
        ),
        sa.CheckConstraint(
            "approval_status IN "
            "('proposed', 'awaiting_approval', 'approved', 'rejected', 'executed', 'failed')",
            name="ck_agent_action_logs_approval_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_agent_action_logs_conversation_id_conversations",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_agent_action_logs"),
    )
    op.create_index(
        "ix_agent_action_logs_group_status",
        "agent_action_logs",
        ["proposal_group_id", "approval_status"],
    )
    op.create_index("ix_agent_action_logs_run_id", "agent_action_logs", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_action_logs_run_id", table_name="agent_action_logs")
    op.drop_index("ix_agent_action_logs_group_status", table_name="agent_action_logs")
    op.drop_table("agent_action_logs")

    op.drop_index("ix_user_action_logs_batch_id", table_name="user_action_logs")
    op.drop_index("ix_user_action_logs_target", table_name="user_action_logs")
    op.drop_table("user_action_logs")

    op.execute("DROP TRIGGER IF EXISTS memories_au")
    op.execute("DROP TRIGGER IF EXISTS memories_ad")
    op.execute("DROP TRIGGER IF EXISTS memories_ai")
    op.execute("DROP TABLE IF EXISTS memories_fts")
    op.drop_index("ix_memories_project_status_archived", table_name="memories")
    op.drop_table("memories")

    op.drop_index("ix_conversation_messages_conv_created", table_name="conversation_messages")
    op.drop_table("conversation_messages")

    op.drop_index("ix_conversations_project_id", table_name="conversations")
    op.drop_index("ix_conversations_goal_id", table_name="conversations")
    op.drop_table("conversations")

    op.drop_table("user_preferences")

    op.drop_index("ix_task_dependencies_depends_on_task_id", table_name="task_dependencies")
    op.drop_table("task_dependencies")

    op.drop_index("ix_tasks_due_date", table_name="tasks")
    op.drop_index("ix_tasks_scheduled_date", table_name="tasks")
    op.drop_index("ix_tasks_project_archived_status", table_name="tasks")
    op.drop_table("tasks")

    op.drop_index("ix_milestones_project_archived_status", table_name="milestones")
    op.drop_table("milestones")

    op.drop_index("ix_projects_goal_archived_status", table_name="projects")
    op.drop_table("projects")

    op.drop_table("goals")
