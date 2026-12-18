"""Application service for conversations, messages, and cross-thread summaries."""

from __future__ import annotations

from sqlalchemy.orm import Session

from orbito.modules.conversations.models import Conversation, ConversationMessage
from orbito.modules.conversations.repository import ConversationsRepository
from orbito.modules.conversations.schemas import (
    ConversationCreate,
    ConversationMessageCreate,
    ConversationMessageResponse,
    ConversationResponse,
    ConversationSummaryItem,
    ConversationSummaryUpdate,
    ConversationUpdate,
)
from orbito.modules.planning.service import PlanningService
from orbito.shared.clock import utc_now_iso
from orbito.shared.errors import ConflictError, NotFoundError, ValidationError
from orbito.shared.ids import generate_uuid7


class ConversationsService:
    """Manages persistent dialogue threads decoupled from LangGraph checkpointer state."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = ConversationsRepository(session)
        self._planning = PlanningService(session)

    def create_conversation(self, payload: ConversationCreate) -> ConversationResponse:
        self._validate_context_scope(goal_id=payload.goal_id, project_id=payload.project_id)
        now = utc_now_iso()
        conv = Conversation(
            id=generate_uuid7(),
            goal_id=payload.goal_id,
            project_id=payload.project_id,
            title=payload.title,
            created_at=now,
            updated_at=now,
        )
        self._repo.add_conversation(conv)
        self._session.commit()
        return ConversationResponse.model_validate(conv)

    def get_conversation(self, conversation_id: str) -> ConversationResponse:
        return ConversationResponse.model_validate(self._require_conversation(conversation_id))

    def list_conversations(
        self,
        *,
        goal_id: str | None = None,
        project_id: str | None = None,
        include_archived: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ConversationResponse]:
        rows = self._repo.list_conversations(
            goal_id=goal_id,
            project_id=project_id,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )
        return [ConversationResponse.model_validate(r) for r in rows]

    def list_active_summaries(
        self,
        *,
        exclude_conversation_id: str | None = None,
        limit: int = 20,
    ) -> list[ConversationSummaryItem]:
        """Return recent non-archived conversation summaries for cross-thread agent awareness."""
        rows = self._repo.list_active_summaries(
            exclude_conversation_id=exclude_conversation_id,
            limit=limit,
        )
        return [ConversationSummaryItem.model_validate(r) for r in rows]

    def update_conversation(
        self,
        conversation_id: str,
        payload: ConversationUpdate,
    ) -> ConversationResponse:
        conv = self._require_conversation(conversation_id)
        updates = payload.model_dump(exclude_unset=True)
        next_goal_id = updates.get("goal_id", conv.goal_id)
        next_project_id = updates.get("project_id", conv.project_id)
        self._validate_context_scope(goal_id=next_goal_id, project_id=next_project_id)

        if "title" in updates and updates["title"] is not None:
            conv.title = updates["title"]
        conv.goal_id = next_goal_id
        conv.project_id = next_project_id
        conv.updated_at = utc_now_iso()
        self._session.commit()
        return ConversationResponse.model_validate(conv)

    def update_summary(
        self,
        conversation_id: str,
        payload: ConversationSummaryUpdate,
    ) -> ConversationResponse:
        conv = self._require_conversation(conversation_id)
        now = utc_now_iso()
        conv.summary = payload.summary
        conv.summary_updated_at = now
        conv.updated_at = now
        self._session.commit()
        return ConversationResponse.model_validate(conv)

    def archive_conversation(self, conversation_id: str) -> ConversationResponse:
        conv = self._require_conversation(conversation_id)
        if conv.archived_at is not None:
            raise ConflictError("Conversation is already archived.", code="already_archived")
        now = utc_now_iso()
        conv.archived_at = now
        conv.updated_at = now
        self._session.commit()
        return ConversationResponse.model_validate(conv)

    def unarchive_conversation(self, conversation_id: str) -> ConversationResponse:
        conv = self._require_conversation(conversation_id)
        if conv.archived_at is None:
            raise ConflictError("Conversation is not archived.", code="not_archived")
        conv.archived_at = None
        conv.updated_at = utc_now_iso()
        self._session.commit()
        return ConversationResponse.model_validate(conv)

    def delete_conversation(self, conversation_id: str) -> None:
        conv = self._require_conversation(conversation_id)
        self._repo.delete_conversation(conv)
        self._session.commit()

    def add_message(
        self,
        conversation_id: str,
        payload: ConversationMessageCreate,
    ) -> ConversationMessageResponse:
        conv = self._require_conversation(conversation_id)
        now = utc_now_iso()
        msg = ConversationMessage(
            id=generate_uuid7(),
            conversation_id=conv.id,
            role=payload.role,
            content=payload.content,
            proposal_group_id=payload.proposal_group_id,
            created_at=now,
        )
        self._repo.add_message(msg)
        conv.updated_at = now
        self._session.commit()
        return ConversationMessageResponse.model_validate(msg)

    def list_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ConversationMessageResponse]:
        self._require_conversation(conversation_id)
        rows = self._repo.list_messages(conversation_id, limit=limit, offset=offset)
        return [ConversationMessageResponse.model_validate(r) for r in rows]

    def list_recent_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 8,
    ) -> list[ConversationMessageResponse]:
        self._require_conversation(conversation_id)
        rows = self._repo.list_recent_messages(conversation_id, limit=limit)
        return [ConversationMessageResponse.model_validate(r) for r in rows]

    def _require_conversation(self, conversation_id: str) -> Conversation:
        conv = self._repo.get_conversation(conversation_id)
        if conv is None:
            raise NotFoundError(f"Conversation '{conversation_id}' not found.")
        return conv

    def _validate_context_scope(
        self,
        *,
        goal_id: str | None,
        project_id: str | None,
    ) -> None:
        if goal_id is not None and project_id is not None:
            raise ValidationError("Conversation cannot be scoped to both a goal and a project.")
        if goal_id is not None:
            self._planning.get_goal(goal_id)
        if project_id is not None:
            self._planning.get_project(project_id)
