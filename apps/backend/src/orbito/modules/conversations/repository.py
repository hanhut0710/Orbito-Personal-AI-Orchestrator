"""Persistence repository for conversations and conversation_messages."""

from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from orbito.modules.conversations.models import Conversation, ConversationMessage


class ConversationsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_conversation(self, conversation: Conversation) -> Conversation:
        self._session.add(conversation)
        self._session.flush()
        return conversation

    def get_conversation(self, conversation_id: str) -> Conversation | None:
        return self._session.get(Conversation, conversation_id)

    def list_conversations(
        self,
        *,
        goal_id: str | None = None,
        project_id: str | None = None,
        include_archived: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Conversation]:
        stmt = select(Conversation)
        if goal_id is not None:
            stmt = stmt.where(Conversation.goal_id == goal_id)
        if project_id is not None:
            stmt = stmt.where(Conversation.project_id == project_id)
        if not include_archived:
            stmt = stmt.where(Conversation.archived_at.is_(None))
        stmt = stmt.order_by(desc(Conversation.updated_at), desc(Conversation.id))
        stmt = stmt.limit(limit).offset(offset)
        return list(self._session.scalars(stmt).all())

    def list_active_summaries(
        self,
        *,
        exclude_conversation_id: str | None = None,
        limit: int = 20,
    ) -> list[Conversation]:
        stmt = select(Conversation).where(
            Conversation.archived_at.is_(None),
            Conversation.summary.is_not(None),
        )
        if exclude_conversation_id is not None:
            stmt = stmt.where(Conversation.id != exclude_conversation_id)
        stmt = stmt.order_by(
            desc(Conversation.summary_updated_at),
            desc(Conversation.updated_at),
            desc(Conversation.id),
        ).limit(limit)
        return list(self._session.scalars(stmt).all())

    def delete_conversation(self, conversation: Conversation) -> None:
        self._session.delete(conversation)
        self._session.flush()

    def add_message(self, message: ConversationMessage) -> ConversationMessage:
        self._session.add(message)
        self._session.flush()
        return message

    def list_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ConversationMessage]:
        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(stmt).all())

    def list_recent_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 8,
    ) -> list[ConversationMessage]:
        """Return the latest `limit` messages in chronological order."""
        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(desc(ConversationMessage.created_at), desc(ConversationMessage.id))
            .limit(limit)
        )
        rows = list(self._session.scalars(stmt).all())
        rows.reverse()
        return rows
