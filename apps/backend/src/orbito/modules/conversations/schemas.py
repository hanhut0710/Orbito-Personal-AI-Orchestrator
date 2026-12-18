"""Pydantic DTO schemas for conversations, messages, and cross-thread summaries."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MessageRole = Literal["user", "assistant", "system"]
DEFAULT_CONVERSATION_TITLE = "Hội thoại mới"
PLACEHOLDER_CONVERSATION_TITLES = frozenset({DEFAULT_CONVERSATION_TITLE, "New Conversation"})


def _clean_non_empty(value: str, field_label: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_label} must not be empty or whitespace.")
    return stripped


class ConversationCreate(BaseModel):
    title: str = Field(default=DEFAULT_CONVERSATION_TITLE, min_length=1, max_length=300)
    goal_id: str | None = None
    project_id: str | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _validate_title(cls, value: object) -> str:
        if value is None:
            return DEFAULT_CONVERSATION_TITLE
        if not isinstance(value, str):
            raise ValueError("Title must be a string.")
        return _clean_non_empty(value, "Title")

    @model_validator(mode="after")
    def _validate_exclusive_arc(self) -> ConversationCreate:
        if self.goal_id is not None and self.project_id is not None:
            raise ValueError("Conversation cannot be scoped to both a goal and a project.")
        return self


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    goal_id: str | None = None
    project_id: str | None = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str | None) -> str | None:
        return _clean_non_empty(value, "Title") if value is not None else None


class ConversationSummaryUpdate(BaseModel):
    summary: str = Field(min_length=1, max_length=8000)

    @field_validator("summary")
    @classmethod
    def _validate_summary(cls, value: str) -> str:
        return _clean_non_empty(value, "Summary")


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    goal_id: str | None
    project_id: str | None
    title: str
    summary: str | None
    summary_updated_at: str | None
    archived_at: str | None
    created_at: str
    updated_at: str


class ConversationSummaryItem(BaseModel):
    """Compact summary payload for cross-conversation agent context retrieval."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    goal_id: str | None
    project_id: str | None
    title: str
    summary: str
    summary_updated_at: str | None


class ConversationMessageCreate(BaseModel):
    role: MessageRole
    content: str = Field(min_length=1)
    proposal_group_id: str | None = None

    @field_validator("content")
    @classmethod
    def _validate_content(cls, value: str) -> str:
        return _clean_non_empty(value, "Content")


class ConversationMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: MessageRole
    content: str
    proposal_group_id: str | None
    created_at: str
