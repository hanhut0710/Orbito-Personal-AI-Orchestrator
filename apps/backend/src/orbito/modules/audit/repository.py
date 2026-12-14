"""Persistence repository for user_action_logs and agent_action_logs."""

from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from orbito.modules.audit.models import AgentActionLog, UserActionLog


class AuditRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_user_action(self, entry: UserActionLog) -> UserActionLog:
        self._session.add(entry)
        self._session.flush()
        return entry

    def get_user_action(self, log_id: str) -> UserActionLog | None:
        return self._session.get(UserActionLog, log_id)

    def list_user_actions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        target_entity_type: str | None = None,
        target_entity_id: str | None = None,
    ) -> list[UserActionLog]:
        stmt = select(UserActionLog)
        if target_entity_type is not None:
            stmt = stmt.where(UserActionLog.target_entity_type == target_entity_type)
        if target_entity_id is not None:
            stmt = stmt.where(UserActionLog.target_entity_id == target_entity_id)
        stmt = stmt.order_by(desc(UserActionLog.created_at), desc(UserActionLog.id))
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.scalars(stmt).all())

    def list_user_actions_by_batch(self, batch_id: str) -> list[UserActionLog]:
        stmt = (
            select(UserActionLog)
            .where(UserActionLog.batch_id == batch_id)
            .order_by(UserActionLog.created_at.asc(), UserActionLog.id.asc())
        )
        return list(self._session.scalars(stmt).all())

    def add_agent_action(self, entry: AgentActionLog) -> AgentActionLog:
        self._session.add(entry)
        self._session.flush()
        return entry

    def get_agent_action(self, log_id: str) -> AgentActionLog | None:
        return self._session.get(AgentActionLog, log_id)

    def list_agent_actions(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        conversation_id: str | None = None,
        proposal_group_id: str | None = None,
        approval_status: str | None = None,
    ) -> list[AgentActionLog]:
        stmt = select(AgentActionLog)
        if conversation_id is not None:
            stmt = stmt.where(AgentActionLog.conversation_id == conversation_id)
        if proposal_group_id is not None:
            stmt = stmt.where(AgentActionLog.proposal_group_id == proposal_group_id)
        if approval_status is not None:
            stmt = stmt.where(AgentActionLog.approval_status == approval_status)
        stmt = stmt.order_by(desc(AgentActionLog.created_at), desc(AgentActionLog.id))
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.scalars(stmt).all())

    def list_agent_actions_by_proposal_group(self, proposal_group_id: str) -> list[AgentActionLog]:
        stmt = (
            select(AgentActionLog)
            .where(AgentActionLog.proposal_group_id == proposal_group_id)
            .order_by(AgentActionLog.created_at.asc(), AgentActionLog.id.asc())
        )
        return list(self._session.scalars(stmt).all())

    def list_agent_actions_by_run(self, run_id: str) -> list[AgentActionLog]:
        stmt = (
            select(AgentActionLog)
            .where(AgentActionLog.run_id == run_id)
            .order_by(AgentActionLog.created_at.asc(), AgentActionLog.id.asc())
        )
        return list(self._session.scalars(stmt).all())
