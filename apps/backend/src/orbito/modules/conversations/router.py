"""FastAPI REST router for conversations, messages, and cross-thread summaries."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from orbito.modules.conversations.schemas import (
    ConversationCreate,
    ConversationMessageCreate,
    ConversationMessageResponse,
    ConversationResponse,
    ConversationSummaryItem,
    ConversationSummaryUpdate,
    ConversationUpdate,
)
from orbito.modules.conversations.service import ConversationsService
from orbito.shared.dependencies import DbSession

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    session: DbSession,
) -> ConversationResponse:
    return ConversationsService(session).create_conversation(payload)


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    session: DbSession,
    goal_id: Annotated[str | None, Query()] = None,
    project_id: Annotated[str | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ConversationResponse]:
    return ConversationsService(session).list_conversations(
        goal_id=goal_id,
        project_id=project_id,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
    )


@router.get("/summaries", response_model=list[ConversationSummaryItem])
def list_active_summaries(
    session: DbSession,
    exclude_conversation_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ConversationSummaryItem]:
    return ConversationsService(session).list_active_summaries(
        exclude_conversation_id=exclude_conversation_id,
        limit=limit,
    )


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(conversation_id: str, session: DbSession) -> ConversationResponse:
    return ConversationsService(session).get_conversation(conversation_id)


@router.patch("/{conversation_id}", response_model=ConversationResponse)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    session: DbSession,
) -> ConversationResponse:
    return ConversationsService(session).update_conversation(conversation_id, payload)


@router.put("/{conversation_id}/summary", response_model=ConversationResponse)
def update_conversation_summary(
    conversation_id: str,
    payload: ConversationSummaryUpdate,
    session: DbSession,
) -> ConversationResponse:
    return ConversationsService(session).update_summary(conversation_id, payload)


@router.post("/{conversation_id}/archive", response_model=ConversationResponse)
def archive_conversation(conversation_id: str, session: DbSession) -> ConversationResponse:
    return ConversationsService(session).archive_conversation(conversation_id)


@router.post("/{conversation_id}/unarchive", response_model=ConversationResponse)
def unarchive_conversation(conversation_id: str, session: DbSession) -> ConversationResponse:
    return ConversationsService(session).unarchive_conversation(conversation_id)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: str, session: DbSession) -> Response:
    ConversationsService(session).delete_conversation(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/messages", response_model=list[ConversationMessageResponse])
def list_messages(
    conversation_id: str,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ConversationMessageResponse]:
    return ConversationsService(session).list_messages(
        conversation_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=ConversationMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_message(
    conversation_id: str,
    payload: ConversationMessageCreate,
    session: DbSession,
) -> ConversationMessageResponse:
    return ConversationsService(session).add_message(conversation_id, payload)
