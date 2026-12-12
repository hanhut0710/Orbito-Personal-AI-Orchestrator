"""Pydantic DTO schemas for singleton user preferences."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ApprovalMode = Literal["always_ask", "auto_tier1"]
_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class UserPreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ollama_base_url: str
    ollama_model: str
    timezone: str
    work_day_start: str
    work_day_end: str
    default_approval_mode: ApprovalMode
    updated_at: str


class UserPreferencesUpdate(BaseModel):
    ollama_base_url: str | None = Field(default=None, min_length=1, max_length=255)
    ollama_model: str | None = Field(default=None, min_length=1, max_length=128)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    work_day_start: str | None = None
    work_day_end: str | None = None
    default_approval_mode: ApprovalMode | None = None

    @field_validator("work_day_start", "work_day_end")
    @classmethod
    def _validate_hhmm(cls, value: str | None) -> str | None:
        if value is not None and not _HHMM_RE.match(value):
            raise ValueError("Time must use 24-hour HH:MM format (e.g., 09:00).")
        return value
