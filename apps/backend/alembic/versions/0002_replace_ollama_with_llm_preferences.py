"""Replace Ollama columns with generic LLM Gemini defaults in user_preferences (ADR-0005).

Revision ID: 0002_replace_ollama_with_llm_preferences
Revises: 0001_initial_schema
Create Date: 2026-12-14
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_replace_ollama_with_llm_preferences"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
LEGACY_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
LEGACY_OLLAMA_MODEL = "qwen2.5:7b"


def upgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch_op:
        batch_op.alter_column(
            "ollama_base_url",
            new_column_name="llm_base_url",
            existing_type=sa.Text(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "ollama_model",
            new_column_name="llm_model",
            existing_type=sa.Text(),
            existing_nullable=False,
        )

    op.execute(
        sa.text(
            "UPDATE user_preferences "
            "SET llm_base_url = :base_url, llm_model = :model "
            "WHERE id = 1"
        ).bindparams(
            base_url=DEFAULT_GEMINI_BASE_URL,
            model=DEFAULT_GEMINI_MODEL,
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch_op:
        batch_op.alter_column(
            "llm_base_url",
            new_column_name="ollama_base_url",
            existing_type=sa.Text(),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "llm_model",
            new_column_name="ollama_model",
            existing_type=sa.Text(),
            existing_nullable=False,
        )

    op.execute(
        sa.text(
            "UPDATE user_preferences "
            "SET ollama_base_url = :base_url, ollama_model = :model "
            "WHERE id = 1"
        ).bindparams(
            base_url=LEGACY_OLLAMA_BASE_URL,
            model=LEGACY_OLLAMA_MODEL,
        )
    )
