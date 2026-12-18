"""Pydantic DTO schemas for AI Agent runs, LLM health, proposals, and decisions (ADR-0004/0005)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from orbito.modules.audit.schemas import AgentActionLogResponse

AgentRunStatus = Literal[
    "queued",
    "running",
    "awaiting_approval",
    "resuming",
    "completed",
    "failed",
    "cancelled",
]
AgentDecisionKind = Literal["approve_all", "approve_selected", "reject_all"]


class LLMHealthResponse(BaseModel):
    online: bool
    provider: str = "gemini"
    base_url: str
    configured_model: str
    api_key_configured: bool
    model_available: bool
    available_models: list[str] = Field(default_factory=list)
    error: str | None = None


class AgentRunCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)

    @field_validator("prompt")
    @classmethod
    def _clean_prompt(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Prompt must not be empty or whitespace.")
        return stripped


class AgentRunStartResponse(BaseModel):
    run_id: str
    conversation_id: str
    status: AgentRunStatus


class AgentDecisionRequest(BaseModel):
    decision: AgentDecisionKind
    selected_log_ids: list[str] = Field(default_factory=list)


class ProposedActionSpec(BaseModel):
    """Structured action proposal emitted by the LLM before risk classification & approval."""

    tool_name: str = Field(min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)
    rationale: str | None = None


class AgentPlanOutput(BaseModel):
    """Structured JSON output contract expected from Google Gemini API JSON mode."""

    assistant_message: str = Field(min_length=1)
    proposals: list[ProposedActionSpec] = Field(default_factory=list)
    summary_update: str | None = None
    conversation_title: str | None = None


class AgentRunStateResponse(BaseModel):
    """Full inspectable state of an agent run (restorable across UI reloads)."""

    run_id: str
    conversation_id: str
    status: AgentRunStatus
    proposal_group_id: str | None = None
    assistant_message: str | None = None
    proposals: list[AgentActionLogResponse] = Field(default_factory=list)
    error: str | None = None
