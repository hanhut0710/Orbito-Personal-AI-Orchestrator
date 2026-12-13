"""Scoped Reversible Undo engine for user_action_logs and agent_action_logs (ADR-0001)."""

from __future__ import annotations

import json
from typing import Any, Protocol

from sqlalchemy.orm import Session

from orbito.modules.audit.models import AgentActionLog, UserActionLog
from orbito.modules.audit.repository import AuditRepository
from orbito.modules.audit.schemas import UndoResultResponse
from orbito.modules.audit.service import AuditService
from orbito.shared.clock import utc_now_iso
from orbito.shared.errors import ConflictError, NotFoundError

REVERSIBLE_ACTIONS = frozenset(
    {"create", "update", "archive", "unarchive", "add_dep", "remove_dep"}
)


class UndoExecutor(Protocol):
    """Protocol implemented by domain services to revert mutations inside an active transaction."""

    def apply_undo(
        self,
        *,
        action_type: str,
        target_entity_type: str,
        target_entity_id: str,
        expected_version: int | None,
        before_state: dict[str, Any] | None,
        after_state: dict[str, Any] | None,
    ) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]: ...


def _parse_json(raw: str | None) -> dict[str, Any] | None:
    if raw is None:
        return None
    parsed: dict[str, Any] = json.loads(raw)
    return parsed


class UndoService:
    """Executes atomic, version-checked Scoped Reversible Undo across audit logs."""

    def __init__(
        self,
        session: Session,
        executors: dict[str, UndoExecutor],
    ) -> None:
        self._session = session
        self._repo = AuditRepository(session)
        self._audit = AuditService(session)
        self._executors = executors

    def undo_user_action(self, log_id: str) -> UndoResultResponse:
        log = self._repo.get_user_action(log_id)
        if log is None:
            raise NotFoundError(f"User action log '{log_id}' not found.")

        if log.batch_id is not None:
            return self.undo_user_batch(log.batch_id)

        return self._revert_user_logs([log], batch_id=None)

    def undo_user_batch(self, batch_id: str) -> UndoResultResponse:
        logs = self._repo.list_user_actions_by_batch(batch_id)
        if not logs:
            raise NotFoundError(f"User action batch '{batch_id}' not found.")
        return self._revert_user_logs(logs, batch_id=batch_id)

    def undo_agent_action(self, log_id: str) -> UndoResultResponse:
        log = self._repo.get_agent_action(log_id)
        if log is None:
            raise NotFoundError(f"Agent action log '{log_id}' not found.")
        return self._revert_agent_logs([log], proposal_group_id=None)

    def undo_agent_proposal_group(self, proposal_group_id: str) -> UndoResultResponse:
        all_logs = self._repo.list_agent_actions_by_proposal_group(proposal_group_id)
        if not all_logs:
            raise NotFoundError(f"Agent proposal group '{proposal_group_id}' not found.")
        executed_logs = [log for log in all_logs if log.approval_status == "executed"]
        if not executed_logs:
            raise ConflictError(
                f"Proposal group '{proposal_group_id}' has no executed actions to undo.",
                code="undo_not_supported",
            )
        return self._revert_agent_logs(executed_logs, proposal_group_id=proposal_group_id)

    def _revert_user_logs(
        self,
        logs: list[UserActionLog],
        *,
        batch_id: str | None,
    ) -> UndoResultResponse:
        # Validate eligibility up front before mutating any state.
        for log in logs:
            if log.undone_at is not None:
                raise ConflictError(
                    f"Action '{log.id}' has already been undone.",
                    code="already_undone",
                )
            if log.action_type not in REVERSIBLE_ACTIONS:
                raise ConflictError(
                    f"Action type '{log.action_type}' cannot be undone.",
                    code="undo_not_supported",
                )
            if log.target_entity_type not in self._executors:
                raise ConflictError(
                    f"No undo handler registered for entity '{log.target_entity_type}'.",
                    code="undo_not_supported",
                )

        now = utc_now_iso()
        undone_log_ids: list[str] = []
        undo_log_ids: list[str] = []

        try:
            # Revert in reverse chronological order so compound ops (e.g. remove_dep + archive)
            # unarchive the task first, then safely restore its dependencies.
            for log in reversed(logs):
                executor = self._executors[log.target_entity_type]
                new_version, undo_before, undo_after = executor.apply_undo(
                    action_type=log.action_type,
                    target_entity_type=log.target_entity_type,
                    target_entity_id=log.target_entity_id,
                    expected_version=log.after_version,
                    before_state=_parse_json(log.before_state_json),
                    after_state=_parse_json(log.after_state_json),
                )
                log.undone_at = now
                undo_entry = self._audit.record_user_action(
                    action_type="undo",
                    target_entity_type=log.target_entity_type,
                    target_entity_id=log.target_entity_id,
                    target_title=log.target_title,
                    after_version=new_version,
                    before_state=undo_before,
                    after_state=undo_after,
                    batch_id=None,
                    undo_of_log_id=log.id,
                )
                undone_log_ids.append(log.id)
                undo_log_ids.append(undo_entry.id)

            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return UndoResultResponse(
            undone_log_ids=undone_log_ids,
            undo_log_ids=undo_log_ids,
            batch_id=batch_id,
        )

    def _revert_agent_logs(
        self,
        logs: list[AgentActionLog],
        *,
        proposal_group_id: str | None,
    ) -> UndoResultResponse:
        for log in logs:
            if log.approval_status != "executed":
                raise ConflictError(
                    f"Agent action '{log.id}' cannot be undone (status: {log.approval_status}).",
                    code="undo_not_supported",
                )
            if log.undone_at is not None:
                raise ConflictError(
                    f"Agent action '{log.id}' has already been undone.",
                    code="already_undone",
                )
            if log.action_type not in REVERSIBLE_ACTIONS:
                raise ConflictError(
                    f"Agent action type '{log.action_type}' cannot be undone.",
                    code="undo_not_supported",
                )
            if log.target_entity_id is None:
                raise ConflictError(
                    f"Agent action '{log.id}' is missing target_entity_id.",
                    code="undo_conflict",
                )
            if log.target_entity_type not in self._executors:
                raise ConflictError(
                    f"No undo handler registered for entity '{log.target_entity_type}'.",
                    code="undo_not_supported",
                )

        now = utc_now_iso()
        undone_log_ids: list[str] = []
        undo_log_ids: list[str] = []

        try:
            # Reverse order ensures child entities (dependencies -> tasks -> milestones)
            # are reverted before their parents so ON DELETE RESTRICT stays satisfied.
            for log in reversed(logs):
                assert log.target_entity_id is not None
                executor = self._executors[log.target_entity_type]
                new_version, undo_before, undo_after = executor.apply_undo(
                    action_type=log.action_type,
                    target_entity_type=log.target_entity_type,
                    target_entity_id=log.target_entity_id,
                    expected_version=log.after_version,
                    before_state=_parse_json(log.before_state_json),
                    after_state=_parse_json(log.after_state_json),
                )
                log.undone_at = now
                undo_entry = self._audit.record_user_action(
                    action_type="undo",
                    target_entity_type=log.target_entity_type,
                    target_entity_id=log.target_entity_id,
                    target_title=log.target_title,
                    after_version=new_version,
                    before_state=undo_before,
                    after_state=undo_after,
                    batch_id=None,
                    undo_of_log_id=log.id,
                )
                undone_log_ids.append(log.id)
                undo_log_ids.append(undo_entry.id)

            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return UndoResultResponse(
            undone_log_ids=undone_log_ids,
            undo_log_ids=undo_log_ids,
            batch_id=proposal_group_id,
        )
