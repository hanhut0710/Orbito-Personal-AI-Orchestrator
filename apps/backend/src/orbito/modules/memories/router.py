"""FastAPI REST router for human-in-the-loop memories and FTS5 retrieval."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from orbito.modules.memories.schemas import (
    MemoryCreate,
    MemoryResponse,
    MemoryStatus,
    MemoryType,
    MemoryUpdate,
)
from orbito.modules.memories.service import MemoriesService
from orbito.shared.dependencies import DbSession

router = APIRouter(prefix="/api/v1/memories", tags=["memories"])


@router.post("/proposals", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def propose_memory(payload: MemoryCreate, session: DbSession) -> MemoryResponse:
    """Create a pending_review memory proposal awaiting explicit human approval."""
    return MemoriesService(session).propose_memory(payload)


@router.post("", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def create_memory(payload: MemoryCreate, session: DbSession) -> MemoryResponse:
    """Create an active memory authored directly by the user."""
    return MemoriesService(session).create_memory(payload)


@router.get("/search", response_model=list[MemoryResponse])
def search_active_memories(
    session: DbSession,
    q: Annotated[str | None, Query()] = None,
    project_id: Annotated[str | None, Query()] = None,
    include_global: Annotated[bool, Query()] = True,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[MemoryResponse]:
    """Search active, non-archived memories via SQLite FTS5 + project/global scope."""
    return MemoriesService(session).search_active_memories(
        query=q,
        project_id=project_id,
        include_global=include_global,
        limit=limit,
    )


@router.get("", response_model=list[MemoryResponse])
def list_memories(
    session: DbSession,
    project_id: Annotated[str | None, Query()] = None,
    include_global: Annotated[bool, Query()] = False,
    memory_status: Annotated[MemoryStatus | None, Query(alias="status")] = None,
    memory_type: Annotated[MemoryType | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[MemoryResponse]:
    return MemoriesService(session).list_memories(
        project_id=project_id,
        include_global=include_global,
        status=memory_status,
        memory_type=memory_type,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
    )


@router.get("/{memory_id}", response_model=MemoryResponse)
def get_memory(memory_id: str, session: DbSession) -> MemoryResponse:
    return MemoriesService(session).get_memory(memory_id)


@router.post("/{memory_id}/approve", response_model=MemoryResponse)
def approve_memory(memory_id: str, session: DbSession) -> MemoryResponse:
    return MemoriesService(session).approve_memory(memory_id)


@router.post("/{memory_id}/reject", response_model=MemoryResponse)
def reject_memory(memory_id: str, session: DbSession) -> MemoryResponse:
    return MemoriesService(session).reject_memory(memory_id)


@router.patch("/{memory_id}", response_model=MemoryResponse)
def update_memory(
    memory_id: str,
    payload: MemoryUpdate,
    session: DbSession,
) -> MemoryResponse:
    return MemoriesService(session).update_memory(memory_id, payload)


@router.post("/{memory_id}/archive", response_model=MemoryResponse)
def archive_memory(memory_id: str, session: DbSession) -> MemoryResponse:
    return MemoriesService(session).archive_memory(memory_id)


@router.post("/{memory_id}/unarchive", response_model=MemoryResponse)
def unarchive_memory(memory_id: str, session: DbSession) -> MemoryResponse:
    return MemoriesService(session).unarchive_memory(memory_id)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: str, session: DbSession) -> Response:
    MemoriesService(session).delete_memory(memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
