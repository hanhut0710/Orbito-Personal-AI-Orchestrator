"""SQLAlchemy 2 ORM model for human-in-the-loop memories (ADR-0001 & ADR-0004)."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbito.shared.clock import utc_now_iso
from orbito.shared.database import Base
from orbito.shared.ids import generate_uuid7

MEMORY_TYPES = "('preference', 'constraint', 'fact', 'project_note')"
MEMORY_STATUSES = "('pending_review', 'active', 'rejected')"


class Memory(Base):
    """Curated long-term context optionally scoped to a project (NULL = global user memory)."""

    __tablename__ = "memories"
    __table_args__ = (
        CheckConstraint(f"memory_type IN {MEMORY_TYPES}", name="memory_type_valid"),
        CheckConstraint(f"status IN {MEMORY_STATUSES}", name="status_valid"),
        Index("ix_memories_project_status_archived", "project_id", "status", "archived_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    project_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_conversation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    memory_type: Mapped[str] = mapped_column(String(20), nullable=False, default="fact")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending_review")
    archived_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
