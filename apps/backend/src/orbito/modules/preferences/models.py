"""SQLAlchemy 2 ORM model for singleton user_preferences (ADR-0001)."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbito.shared.clock import utc_now_iso
from orbito.shared.database import Base

APPROVAL_MODES = "('always_ask', 'auto_tier1')"


class UserPreferences(Base):
    """Typed singleton settings row enforced by CHECK (id = 1)."""

    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton_row"),
        CheckConstraint(
            f"default_approval_mode IN {APPROVAL_MODES}",
            name="approval_mode_valid",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    ollama_base_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="http://127.0.0.1:11434",
    )
    ollama_model: Mapped[str] = mapped_column(Text, nullable=False, default="qwen2.5:7b")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    work_day_start: Mapped[str] = mapped_column(String(5), nullable=False, default="09:00")
    work_day_end: Mapped[str] = mapped_column(String(5), nullable=False, default="18:00")
    default_approval_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="always_ask",
    )
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
