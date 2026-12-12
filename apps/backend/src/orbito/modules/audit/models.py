"""SQLAlchemy 2 ORM models for split user_action_logs and agent_action_logs (ADR-0001)."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbito.shared.clock import utc_now_iso
from orbito.shared.database import Base
from orbito.shared.ids import generate_uuid7

USER_ACTION_TYPES = (
    "('create', 'update', 'archive', 'unarchive', 'delete', 'add_dep', 'remove_dep', 'undo')"
)
AGENT_RISK_LEVELS = "('tier0', 'tier1', 'tier2')"
AGENT_APPROVAL_STATUSES = (
    "('proposed', 'awaiting_approval', 'approved', 'rejected', 'executed', 'failed')"
)


class UserActionLog(Base):
    """Append-only audit log for direct user mutations, supporting Scoped Reversible Undo."""

    __tablename__ = "user_action_logs"
    __table_args__ = (
        CheckConstraint(f"action_type IN {USER_ACTION_TYPES}", name="action_type_valid"),
        Index("ix_user_action_logs_target", "target_entity_type", "target_entity_id"),
        Index("ix_user_action_logs_batch_id", "batch_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    batch_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action_type: Mapped[str] = mapped_column(String(20), nullable=False)
    target_entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    before_state_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_state_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    undone_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    undo_of_log_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)


class AgentActionLog(Base):
    """Audit and approval lifecycle log for AI agent proposals and executions (no Tier 3 in MVP)."""

    __tablename__ = "agent_action_logs"
    __table_args__ = (
        CheckConstraint(f"risk_level IN {AGENT_RISK_LEVELS}", name="risk_level_valid"),
        CheckConstraint(
            f"approval_status IN {AGENT_APPROVAL_STATUSES}",
            name="approval_status_valid",
        ),
        Index("ix_agent_action_logs_group_status", "proposal_group_id", "approval_status"),
        Index("ix_agent_action_logs_run_id", "run_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    conversation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    proposal_group_id: Mapped[str] = mapped_column(String(36), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    action_type: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(20), nullable=False, default="proposed")
    target_entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    request_payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    before_state_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_state_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    executed_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    undone_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    undo_of_log_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
