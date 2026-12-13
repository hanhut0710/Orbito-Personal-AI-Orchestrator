"""FastAPI REST router for split audit logs and Scoped Reversible Undo."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy.orm import Session

from orbito.modules.audit.schemas import (
    AgentActionLogResponse,
    UndoResultResponse,
    UserActionLogResponse,
)
from orbito.modules.audit.service import AuditService
from orbito.modules.audit.undo import UndoExecutor, UndoService
from orbito.modules.planning.service import PlanningService
from orbito.shared.dependencies import DbSession

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


def _build_undo_service(session: Session) -> UndoService:
    planning = PlanningService(session)
    executors: dict[str, UndoExecutor] = {
        "goal": planning,
        "project": planning,
        "milestone": planning,
        "task": planning,
        "task_dependency": planning,
    }
    return UndoService(session, executors=executors)


@router.get("/user-actions", response_model=list[UserActionLogResponse])
def list_user_actions(
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    target_entity_type: Annotated[str | None, Query()] = None,
    target_entity_id: Annotated[str | None, Query()] = None,
) -> list[UserActionLogResponse]:
    return AuditService(session).list_user_actions(
        limit=limit,
        offset=offset,
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
    )


@router.get("/agent-actions", response_model=list[AgentActionLogResponse])
def list_agent_actions(
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    conversation_id: Annotated[str | None, Query()] = None,
    proposal_group_id: Annotated[str | None, Query()] = None,
    approval_status: Annotated[str | None, Query()] = None,
) -> list[AgentActionLogResponse]:
    return AuditService(session).list_agent_actions(
        limit=limit,
        offset=offset,
        conversation_id=conversation_id,
        proposal_group_id=proposal_group_id,
        approval_status=approval_status,
    )


@router.post("/user-actions/{log_id}/undo", response_model=UndoResultResponse)
def undo_user_action(log_id: str, session: DbSession) -> UndoResultResponse:
    return _build_undo_service(session).undo_user_action(log_id)


@router.post("/user-batches/{batch_id}/undo", response_model=UndoResultResponse)
def undo_user_batch(batch_id: str, session: DbSession) -> UndoResultResponse:
    return _build_undo_service(session).undo_user_batch(batch_id)


@router.post("/agent-actions/{log_id}/undo", response_model=UndoResultResponse)
def undo_agent_action(log_id: str, session: DbSession) -> UndoResultResponse:
    return _build_undo_service(session).undo_agent_action(log_id)


@router.post(
    "/agent-proposal-groups/{proposal_group_id}/undo",
    response_model=UndoResultResponse,
)
def undo_agent_proposal_group(
    proposal_group_id: str,
    session: DbSession,
) -> UndoResultResponse:
    return _build_undo_service(session).undo_agent_proposal_group(proposal_group_id)
