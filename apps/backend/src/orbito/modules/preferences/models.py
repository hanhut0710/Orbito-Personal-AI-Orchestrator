"""SQLAlchemy 2 ORM model for singleton user_preferences (ADR-0001 & ADR-0005)."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from orbito.shared.clock import utc_now_iso
from orbito.shared.database import Base

APPROVAL_MODES = "('always_ask', 'auto_tier1')"
DEFAULT_LLM_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"


class UserPreferences(Base):
    """Typed singleton settings row enforced by CHECK (id = 1).

    Never stores user LLM API keys; secrets live exclusively in Windows Credential Manager
    via `SecretStoreProtocol` (ADR-0005).
    """

    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint("id = 1", name="singleton_row"),
        CheckConstraint(
            f"default_approval_mode IN {APPROVAL_MODES}",
            name="approval_mode_valid",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    llm_base_url: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=DEFAULT_LLM_BASE_URL,
    )
    llm_model: Mapped[str] = mapped_column(Text, nullable=False, default=DEFAULT_LLM_MODEL)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    work_day_start: Mapped[str] = mapped_column(String(5), nullable=False, default="09:00")
    work_day_end: Mapped[str] = mapped_column(String(5), nullable=False, default="18:00")
    default_approval_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="always_ask",
    )
    updated_at: Mapped[str] = mapped_column(Text, nullable=False, default=utc_now_iso)
