"""Pydantic DTO schemas for singleton user preferences and Gemini API key management."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ApprovalMode = Literal["always_ask", "auto_tier1"]
AllowedLlmModel = Literal["gemini-3.5-flash-lite", "gemini-3.5-flash"]
_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class UserPreferencesResponse(BaseModel):
    id: int
    llm_base_url: str
    llm_model: str
    llm_api_key_configured: bool
    llm_api_key_masked: str | None
    timezone: str
    work_day_start: str
    work_day_end: str
    default_approval_mode: ApprovalMode
    updated_at: str


class UserPreferencesUpdate(BaseModel):
    llm_base_url: str | None = Field(default=None, min_length=1, max_length=255)
    llm_model: AllowedLlmModel | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    work_day_start: str | None = None
    work_day_end: str | None = None
    default_approval_mode: ApprovalMode | None = None

    @field_validator("llm_base_url")
    @classmethod
    def _validate_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned or not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("LLM Base URL must start with https:// or http://.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def _validate_non_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be empty or whitespace.")
        return cleaned

    @field_validator("work_day_start", "work_day_end")
    @classmethod
    def _validate_hhmm(cls, value: str | None) -> str | None:
        if value is not None and not _HHMM_RE.match(value):
            raise ValueError("Time must use 24-hour HH:MM format (e.g., 09:00).")
        return value


class LlmApiKeyUpdate(BaseModel):
    """Write-only payload for storing the user's Gemini API key in Windows Credential Manager."""

    api_key: str = Field(min_length=1, max_length=512)

    @field_validator("api_key")
    @classmethod
    def _clean_api_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("API key must not be empty or whitespace.")
        return cleaned
