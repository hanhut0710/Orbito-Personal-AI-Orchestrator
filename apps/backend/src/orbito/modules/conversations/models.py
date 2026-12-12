"""SQLAlchemy 2 ORM models for conversations and conversation_messages (ADR-0001)."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbito.shared.clock import utc_now_iso
from orbito.shared.database import Base
from orbito.shared.ids import generate_uuid7

MESSAGE_ROLES = "('user', 'assistant', 'system')"


class Conversation(Base):
    """Persistent user-agent conversation optionally scoped to one Goal OR one Project."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "NOT (goal_id IS NOT NULL AND project_id IS NOT NULL)",
            name="exclusive_context_arc",
        ),
        Index("ix_conversations_goal_id", "goal_id"),
        Index("ix_conversations_project_id", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    goal_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("goals.id", ondelete="SET NULL"),
        nullable=True,
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_updated_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)


class ConversationMessage(Base):
    """Clean UI-facing dialogue message decoupled from LangGraph checkpointer internals."""

    __tablename__ = "conversation_messages"
    __table_args__ = (
        CheckConstraint(f"role IN {MESSAGE_ROLES}", name="role_valid"),
        Index("ix_conversation_messages_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    proposal_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
