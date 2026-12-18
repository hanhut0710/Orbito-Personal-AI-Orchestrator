"""Application service for human-in-the-loop memories and FTS5 retrieval (ADR-0001 & ADR-0004)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from orbito.modules.conversations.service import ConversationsService
from orbito.modules.memories.models import Memory
from orbito.modules.memories.repository import MemoriesRepository
from orbito.modules.memories.schemas import MemoryCreate, MemoryResponse, MemoryUpdate
from orbito.modules.planning.service import PlanningService
from orbito.shared.clock import utc_now_iso
from orbito.shared.errors import ConflictError, NotFoundError
from orbito.shared.ids import generate_uuid7


class MemoriesService:
    """Enforces human-in-the-loop memory review and active-only FTS5 retrieval."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = MemoriesRepository(session)
        self._planning = PlanningService(session)
        self._conversations = ConversationsService(session)

    def propose_memory(self, payload: MemoryCreate) -> MemoryResponse:
        """Create a candidate memory in `pending_review` state (used by AI Agent / proposals)."""
        return self._create_with_status(payload, status="pending_review")

    def create_memory(self, payload: MemoryCreate) -> MemoryResponse:
        """Create an immediately `active` memory authored directly by the user."""
        return self._create_with_status(payload, status="active")

    def _create_with_status(self, payload: MemoryCreate, *, status: str) -> MemoryResponse:
        self._validate_references(
            project_id=payload.project_id,
            source_conversation_id=payload.source_conversation_id,
        )
        now = utc_now_iso()
        mem = Memory(
            id=generate_uuid7(),
            project_id=payload.project_id,
            source_conversation_id=payload.source_conversation_id,
            content=payload.content,
            memory_type=payload.memory_type,
            status=status,
            created_at=now,
            updated_at=now,
        )
        self._repo.add_memory(mem)
        self._session.commit()
        return MemoryResponse.model_validate(mem)

    def get_memory(self, memory_id: str) -> MemoryResponse:
        return MemoryResponse.model_validate(self._require_memory(memory_id))

    def list_memories(
        self,
        *,
        project_id: str | None = None,
        include_global: bool = False,
        status: str | None = None,
        memory_type: str | None = None,
        include_archived: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MemoryResponse]:
        rows = self._repo.list_memories(
            project_id=project_id,
            include_global=include_global,
            status=status,
            memory_type=memory_type,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )
        return [MemoryResponse.model_validate(r) for r in rows]

    def list_core_active_memories(
        self,
        *,
        project_id: str | None = None,
        include_global: bool = True,
        limit: int = 5,
    ) -> list[MemoryResponse]:
        """Return top active preference and constraint memories in scope."""
        rows = self._repo.list_core_active_memories(
            project_id=project_id,
            include_global=include_global,
            limit=limit,
        )
        return [MemoryResponse.model_validate(r) for r in rows]

    def search_active_memories(
        self,
        *,
        query: str | None = None,
        project_id: str | None = None,
        include_global: bool = True,
        limit: int = 20,
    ) -> list[MemoryResponse]:
        """Retrieve ONLY user-approved (`active`), non-archived memories via FTS5 + scope filter."""
        rows = self._repo.search_active_memories_fts(
            query=query,
            project_id=project_id,
            include_global=include_global,
            limit=limit,
        )
        return [MemoryResponse.model_validate(r) for r in rows]

    def approve_memory(self, memory_id: str) -> MemoryResponse:
        mem = self._require_memory(memory_id)
        if mem.status != "pending_review":
            raise ConflictError(
                f"Only pending_review memories can be approved (current status: {mem.status}).",
                code="invalid_memory_state",
            )
        mem.status = "active"
        mem.updated_at = utc_now_iso()
        self._session.commit()
        return MemoryResponse.model_validate(mem)

    def reject_memory(self, memory_id: str) -> MemoryResponse:
        mem = self._require_memory(memory_id)
        if mem.status != "pending_review":
            raise ConflictError(
                f"Only pending_review memories can be rejected (current status: {mem.status}).",
                code="invalid_memory_state",
            )
        mem.status = "rejected"
        mem.updated_at = utc_now_iso()
        self._session.commit()
        return MemoryResponse.model_validate(mem)

    def update_memory(self, memory_id: str, payload: MemoryUpdate) -> MemoryResponse:
        mem = self._require_memory(memory_id)
        updates = payload.model_dump(exclude_unset=True)
        if "project_id" in updates and updates["project_id"] is not None:
            self._planning.get_project(updates["project_id"])
        for field_name, value in updates.items():
            if field_name == "project_id" or value is not None:
                setattr(mem, field_name, value)
        mem.updated_at = utc_now_iso()
        self._session.commit()
        return MemoryResponse.model_validate(mem)

    def archive_memory(self, memory_id: str) -> MemoryResponse:
        mem = self._require_memory(memory_id)
        if mem.archived_at is not None:
            raise ConflictError("Memory is already archived.", code="already_archived")
        now = utc_now_iso()
        mem.archived_at = now
        mem.updated_at = now
        self._session.commit()
        return MemoryResponse.model_validate(mem)

    def unarchive_memory(self, memory_id: str) -> MemoryResponse:
        mem = self._require_memory(memory_id)
        if mem.archived_at is None:
            raise ConflictError("Memory is not archived.", code="not_archived")
        mem.archived_at = None
        mem.updated_at = utc_now_iso()
        self._session.commit()
        return MemoryResponse.model_validate(mem)

    def delete_memory(self, memory_id: str) -> None:
        mem = self._require_memory(memory_id)
        self._repo.delete_memory(mem)
        self._session.commit()

    def _require_memory(self, memory_id: str) -> Memory:
        mem = self._repo.get_memory(memory_id)
        if mem is None:
            raise NotFoundError(f"Memory '{memory_id}' not found.")
        return mem

    def _validate_references(
        self,
        *,
        project_id: str | None,
        source_conversation_id: str | None,
    ) -> None:
        if project_id is not None:
            self._planning.get_project(project_id)
        if source_conversation_id is not None:
            self._conversations.get_conversation(source_conversation_id)
