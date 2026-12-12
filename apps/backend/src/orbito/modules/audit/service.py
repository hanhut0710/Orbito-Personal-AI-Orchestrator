"""Application service for transactional audit log recording and querying."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from orbito.modules.audit.models import UserActionLog
from orbito.modules.audit.repository import AuditRepository
from orbito.modules.audit.schemas import (
    AgentActionLogResponse,
    UserActionLogResponse,
    UserActionType,
)
from orbito.shared.clock import utc_now_iso
from orbito.shared.ids import generate_uuid7


def serialize_state(state: dict[str, Any] | None) -> str | None:
    """Serialize entity state deterministically for audit and Undo snapshots."""
    if state is None:
        return None
    return json.dumps(state, sort_keys=True, ensure_ascii=False)


class AuditService:
    """Public service used by domain modules to record transactional audit entries."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = AuditRepository(session)

    def record_user_action(
        self,
        *,
        action_type: UserActionType,
        target_entity_type: str,
        target_entity_id: str,
        target_title: str | None = None,
        after_version: int | None = None,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
        batch_id: str | None = None,
        undo_of_log_id: str | None = None,
    ) -> UserActionLog:
        """Stage a UserActionLog row within the caller's active SQLite transaction.

        Callers are responsible for calling `session.commit()` once so domain mutations
        and audit log rows commit atomically.
        """
        entry = UserActionLog(
            id=generate_uuid7(),
            batch_id=batch_id,
            action_type=action_type,
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
            target_title=target_title,
            after_version=after_version,
            before_state_json=serialize_state(before_state),
            after_state_json=serialize_state(after_state),
            undo_of_log_id=undo_of_log_id,
            created_at=utc_now_iso(),
        )
        return self._repo.add_user_action(entry)

    def list_user_actions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        target_entity_type: str | None = None,
        target_entity_id: str | None = None,
    ) -> list[UserActionLogResponse]:
        rows = self._repo.list_user_actions(
            limit=limit,
            offset=offset,
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
        )
        return [UserActionLogResponse.model_validate(row) for row in rows]

    def list_agent_actions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        conversation_id: str | None = None,
        proposal_group_id: str | None = None,
        approval_status: str | None = None,
    ) -> list[AgentActionLogResponse]:
        rows = self._repo.list_agent_actions(
            limit=limit,
            offset=offset,
            conversation_id=conversation_id,
            proposal_group_id=proposal_group_id,
            approval_status=approval_status,
        )
        return [AgentActionLogResponse.model_validate(row) for row in rows]
