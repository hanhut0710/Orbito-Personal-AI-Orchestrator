"""Pydantic DTO schemas for split user/agent audit logs and Undo responses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

UserActionType = Literal[
    "create",
    "update",
    "archive",
    "unarchive",
    "delete",
    "add_dep",
    "remove_dep",
    "undo",
]
AgentRiskLevel = Literal["tier0", "tier1", "tier2"]
AgentApprovalStatus = Literal[
    "proposed",
    "awaiting_approval",
    "approved",
    "rejected",
    "executed",
    "failed",
]


class UserActionLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    batch_id: str | None
    action_type: UserActionType
    target_entity_type: str
    target_entity_id: str
    target_title: str | None
    after_version: int | None
    before_state_json: str | None
    after_state_json: str | None
    undone_at: str | None
    undo_of_log_id: str | None
    created_at: str


class AgentActionLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str | None
    run_id: str
    proposal_group_id: str
    tool_name: str
    action_type: str
    risk_level: AgentRiskLevel
    approval_status: AgentApprovalStatus
    target_entity_type: str
    target_entity_id: str | None
    target_title: str | None
    after_version: int | None
    request_payload_json: str
    before_state_json: str | None
    after_state_json: str | None
    error_message: str | None
    decided_at: str | None
    executed_at: str | None
    undone_at: str | None
    undo_of_log_id: str | None
    created_at: str


class UndoResultResponse(BaseModel):
    """Structured result returned after undoing a single log entry or atomic batch."""

    undone_log_ids: list[str]
    undo_log_ids: list[str]
    batch_id: str | None
