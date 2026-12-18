"""Persistence repository for memories with Structured Filter + SQLite FTS5 search."""

from __future__ import annotations

import re

from sqlalchemy import desc, or_, select, text
from sqlalchemy.orm import Session

from orbito.modules.memories.models import Memory

# Unicode word tokens safe for FTS5 quoted phrase matching.
_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
_MAX_FTS_TOKENS = 24


def build_fts5_match_query(raw_query: str, *, match_all: bool = False) -> str | None:
    """Convert arbitrary user/agent search text into a safe FTS5 MATCH expression.

    Defaults to `OR` matching ranked by `bm25(memories_fts)` so natural multi-word
    prompts still recall relevant memories even when only a subset of tokens overlaps.
    """
    raw_tokens = _TOKEN_RE.findall(raw_query)
    if not raw_tokens:
        return None

    deduped: list[str] = []
    seen: set[str] = set()
    for token in raw_tokens:
        key = token.casefold()
        if key not in seen:
            seen.add(key)
            deduped.append(token)

    # Drop single-character noise when longer meaningful tokens exist.
    meaningful = [token for token in deduped if len(token) >= 2]
    selected = (meaningful or deduped)[:_MAX_FTS_TOKENS]
    joiner = " AND " if match_all else " OR "
    return joiner.join(f'"{token}"' for token in selected)


class MemoriesRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_memory(self, memory: Memory) -> Memory:
        self._session.add(memory)
        self._session.flush()
        return memory

    def get_memory(self, memory_id: str) -> Memory | None:
        return self._session.get(Memory, memory_id)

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
    ) -> list[Memory]:
        stmt = select(Memory)
        if project_id is not None:
            if include_global:
                stmt = stmt.where(
                    or_(Memory.project_id == project_id, Memory.project_id.is_(None))
                )
            else:
                stmt = stmt.where(Memory.project_id == project_id)
        if status is not None:
            stmt = stmt.where(Memory.status == status)
        if memory_type is not None:
            stmt = stmt.where(Memory.memory_type == memory_type)
        if not include_archived:
            stmt = stmt.where(Memory.archived_at.is_(None))
        stmt = stmt.order_by(desc(Memory.updated_at), desc(Memory.id)).limit(limit).offset(offset)
        return list(self._session.scalars(stmt).all())

    def list_core_active_memories(
        self,
        *,
        project_id: str | None = None,
        include_global: bool = True,
        limit: int = 5,
    ) -> list[Memory]:
        """Return recent active preference/constraint memories in scope for guaranteed recall."""
        stmt = select(Memory).where(
            Memory.status == "active",
            Memory.archived_at.is_(None),
            Memory.memory_type.in_(("preference", "constraint")),
        )
        if project_id is not None:
            if include_global:
                stmt = stmt.where(
                    or_(Memory.project_id == project_id, Memory.project_id.is_(None))
                )
            else:
                stmt = stmt.where(Memory.project_id == project_id)
        stmt = stmt.order_by(desc(Memory.updated_at), desc(Memory.id)).limit(limit)
        return list(self._session.scalars(stmt).all())

    def search_active_memories_fts(
        self,
        *,
        query: str | None,
        project_id: str | None = None,
        include_global: bool = True,
        limit: int = 20,
    ) -> list[Memory]:
        """Search ONLY active, non-archived memories via Structured Filters + SQLite FTS5.

        When `query` has no searchable tokens (or is omitted), falls back cleanly to
        structured recency retrieval for the requested scope.
        """
        fts_expr = build_fts5_match_query(query) if query is not None else None
        if fts_expr is None:
            return self.list_memories(
                project_id=project_id,
                include_global=include_global,
                status="active",
                include_archived=False,
                limit=limit,
            )

        scope_clause = ""
        params: dict[str, object] = {"fts_query": fts_expr, "limit": limit}
        if project_id is not None:
            params["project_id"] = project_id
            if include_global:
                scope_clause = "AND (m.project_id = :project_id OR m.project_id IS NULL)"
            else:
                scope_clause = "AND m.project_id = :project_id"

        sql = text(
            f"""
            SELECT m.id
            FROM memories m
            JOIN memories_fts fts ON m.rowid = fts.rowid
            WHERE memories_fts MATCH :fts_query
              AND m.status = 'active'
              AND m.archived_at IS NULL
              {scope_clause}
            ORDER BY bm25(memories_fts), m.updated_at DESC
            LIMIT :limit
            """
        )
        rows = self._session.execute(sql, params).fetchall()
        matched_ids: list[str] = [str(row[0]) for row in rows]
        if not matched_ids:
            return []

        rows_by_id = {
            row.id: row
            for row in self._session.scalars(select(Memory).where(Memory.id.in_(matched_ids))).all()
        }
        return [rows_by_id[mid] for mid in matched_ids if mid in rows_by_id]

    def delete_memory(self, memory: Memory) -> None:
        self._session.delete(memory)
        self._session.flush()
