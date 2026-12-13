"""Pydantic DTO schemas for human-in-the-loop memories and FTS5 retrieval."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MemoryType = Literal["preference", "constraint", "fact", "project_note"]
MemoryStatus = Literal["pending_review", "active", "rejected"]


def _clean_content(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("Memory content must not be empty or whitespace.")
    return stripped


class MemoryCreate(BaseModel):
    """Payload for creating or proposing a memory."""

    content: str = Field(min_length=1, max_length=4000)
    memory_type: MemoryType = "fact"
    project_id: str | None = None
    source_conversation_id: str | None = None

    @field_validator("content")
    @classmethod
    def _validate_content(cls, value: str) -> str:
        return _clean_content(value)


class MemoryUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    memory_type: MemoryType | None = None
    project_id: str | None = None

    @field_validator("content")
    @classmethod
    def _validate_content(cls, value: str | None) -> str | None:
        return _clean_content(value) if value is not None else None


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str | None
    source_conversation_id: str | None
    content: str
    memory_type: MemoryType
    status: MemoryStatus
    archived_at: str | None
    created_at: str
    updated_at: str
