"""Async AgentRunManager for LangGraph execution, interrupt/resume, cancel, and SSE streaming."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from sqlalchemy.orm import Session, sessionmaker

from orbito.modules.agent.graph import build_agent_graph
from orbito.modules.agent.llm_client import GeminiHttpClient, LLMClientProtocol
from orbito.modules.agent.schemas import (
    AgentDecisionRequest,
    AgentRunStartResponse,
    AgentRunStateResponse,
    AgentRunStatus,
    LLMHealthResponse,
)
from orbito.modules.audit.service import AuditService
from orbito.modules.conversations.schemas import ConversationMessageCreate
from orbito.modules.conversations.service import ConversationsService
from orbito.modules.preferences.service import PreferencesService
from orbito.shared.errors import ConflictError, NotFoundError
from orbito.shared.ids import generate_uuid7
from orbito.shared.secrets import KeyringSecretStore, SecretStoreProtocol


@dataclass
class _RunRecord:
    run_id: str
    conversation_id: str
    status: AgentRunStatus = "queued"
    proposal_group_id: str | None = None
    assistant_message: str | None = None
    error: str | None = None
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task[None] | None = None


class AgentRunManager:
    """Coordinates LangGraph runs, `agent_checkpoints.db`, and SSE streams (ADR-0004)."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        checkpoints_db_path: Path,
        llm_client: LLMClientProtocol | None = None,
        secret_store: SecretStoreProtocol | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._checkpoints_db_path = checkpoints_db_path
        self._llm_client: LLMClientProtocol = llm_client or GeminiHttpClient()
        self._secret_store: SecretStoreProtocol = secret_store or KeyringSecretStore()
        self._runs: dict[str, _RunRecord] = {}
        self._conn: aiosqlite.Connection | None = None
        self._checkpointer: AsyncSqliteSaver | None = None
        self._init_lock = asyncio.Lock()

    async def _ensure_checkpointer(self) -> AsyncSqliteSaver:
        async with self._init_lock:
            if self._checkpointer is None:
                self._checkpoints_db_path.parent.mkdir(parents=True, exist_ok=True)
                self._conn = await aiosqlite.connect(str(self._checkpoints_db_path))
                self._checkpointer = AsyncSqliteSaver(self._conn)
                await self._checkpointer.setup()
            return self._checkpointer

    async def close(self) -> None:
        for rec in self._runs.values():
            if rec.task is not None and not rec.task.done():
                rec.task.cancel()
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
            self._checkpointer = None

    async def check_llm_health(self) -> LLMHealthResponse:
        session = self._session_factory()
        try:
            prefs = PreferencesService(session, self._secret_store).get_preferences()
        finally:
            session.close()
        api_key = self._secret_store.get_gemini_api_key()
        return await self._llm_client.check_health(
            base_url=prefs.llm_base_url,
            configured_model=prefs.llm_model,
            api_key=api_key,
        )

    async def start_run(self, conversation_id: str, prompt: str) -> AgentRunStartResponse:
        # Validate conversation and persist the user's message immediately.
        session = self._session_factory()
        try:
            conv_svc = ConversationsService(session)
            conv_svc.get_conversation(conversation_id)
            conv_svc.add_message(
                conversation_id,
                ConversationMessageCreate(role="user", content=prompt),
            )
        finally:
            session.close()

        run_id = generate_uuid7()
        record = _RunRecord(run_id=run_id, conversation_id=conversation_id, status="running")
        self._runs[run_id] = record
        self._push_event_sync(record, "status_changed", {"status": "running"})

        record.task = asyncio.create_task(self._execute_initial(record, prompt))
        return AgentRunStartResponse(
            run_id=run_id,
            conversation_id=conversation_id,
            status="running",
        )

    async def submit_decision(
        self,
        run_id: str,
        payload: AgentDecisionRequest,
    ) -> AgentRunStateResponse:
        record = self._runs.get(run_id)
        if record is None:
            # Support resuming runs after UI/process reload if persisted in orbito.db.
            state = self.get_run_state(run_id)
            if state.status != "awaiting_approval":
                raise ConflictError(
                    f"Run '{run_id}' is not awaiting approval (status: {state.status}).",
                    code="invalid_run_state",
                )
            record = _RunRecord(
                run_id=run_id,
                conversation_id=state.conversation_id,
                status="awaiting_approval",
                proposal_group_id=state.proposal_group_id,
            )
            self._runs[run_id] = record

        if record.status != "awaiting_approval":
            raise ConflictError(
                f"Run '{run_id}' is not awaiting approval (status: {record.status}).",
                code="invalid_run_state",
            )

        record.status = "resuming"
        await self._push_event(record, "status_changed", {"status": "resuming"})
        await self._execute_resume(record, payload)
        return self.get_run_state(run_id)

    async def cancel_run(self, run_id: str) -> AgentRunStateResponse:
        record = self._runs.get(run_id)
        if record is None:
            raise NotFoundError(f"Agent run '{run_id}' not found.")

        if record.task is not None and not record.task.done():
            record.task.cancel()
        record.status = "cancelled"
        await self._push_event(record, "status_changed", {"status": "cancelled"})
        return self.get_run_state(run_id)

    def get_run_state(self, run_id: str) -> AgentRunStateResponse:
        session = self._session_factory()
        try:
            proposals = AuditService(session).list_agent_actions_by_run(run_id)
        finally:
            session.close()

        record = self._runs.get(run_id)
        if record is not None:
            return AgentRunStateResponse(
                run_id=record.run_id,
                conversation_id=record.conversation_id,
                status=record.status,
                proposal_group_id=record.proposal_group_id
                or (proposals[0].proposal_group_id if proposals else None),
                assistant_message=record.assistant_message,
                proposals=proposals,
                error=record.error,
            )

        if not proposals:
            raise NotFoundError(f"Agent run '{run_id}' not found.")

        any_pending = any(p.approval_status == "awaiting_approval" for p in proposals)
        reconstructed_status: AgentRunStatus = "awaiting_approval" if any_pending else "completed"
        return AgentRunStateResponse(
            run_id=run_id,
            conversation_id=proposals[0].conversation_id or "",
            status=reconstructed_status,
            proposal_group_id=proposals[0].proposal_group_id,
            assistant_message=None,
            proposals=proposals,
            error=None,
        )

    async def stream_events(self, run_id: str) -> AsyncGenerator[str, None]:
        record = self._runs.get(run_id)
        if record is None:
            state = self.get_run_state(run_id)
            yield self._format_sse("status_changed", state.model_dump())
            return

        cursor = 0
        terminal_statuses = {"completed", "failed", "cancelled"}
        while True:
            async with record.condition:
                while cursor >= len(record.events) and record.status not in terminal_statuses:
                    if record.status == "awaiting_approval":
                        # Flush and pause stream cleanly once approval_required has been sent.
                        return
                    await record.condition.wait()

                batch = record.events[cursor:]
                cursor = len(record.events)
                current_status = record.status

            for event_name, payload in batch:
                yield self._format_sse(event_name, payload)

            if current_status in terminal_statuses or current_status == "awaiting_approval":
                return

    async def _execute_initial(self, record: _RunRecord, prompt: str) -> None:
        loop = asyncio.get_running_loop()

        def emit(event_name: str, data: dict[str, Any]) -> None:
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(self._push_event(record, event_name, data))
            )

        try:
            checkpointer = await self._ensure_checkpointer()
            graph = build_agent_graph(
                session_factory=self._session_factory,
                llm_client=self._llm_client,
                secret_store=self._secret_store,
                checkpointer=checkpointer,
                emit_event=emit,
            )
            config: dict[str, Any] = {"configurable": {"thread_id": record.run_id}}
            result = await graph.ainvoke(
                {
                    "run_id": record.run_id,
                    "conversation_id": record.conversation_id,
                    "prompt": prompt,
                },
                config=config,
            )
            snapshot = await graph.aget_state(config)
            record.assistant_message = result.get("assistant_message")
            record.proposal_group_id = result.get("proposal_group_id")
            record.error = result.get("error")

            if snapshot.next:
                record.status = "awaiting_approval"
                await self._push_event(
                    record,
                    "status_changed",
                    {
                        "status": "awaiting_approval",
                        "proposal_group_id": record.proposal_group_id,
                    },
                )
            else:
                record.status = "completed"
                await self._push_event(
                    record,
                    "run_completed",
                    {
                        "run_id": record.run_id,
                        "status": "completed",
                        "assistant_message": record.assistant_message,
                    },
                )
        except asyncio.CancelledError:
            record.status = "cancelled"
            await self._push_event(record, "status_changed", {"status": "cancelled"})
        except Exception as exc:
            record.status = "failed"
            record.error = str(exc)
            await self._push_event(
                record,
                "run_failed",
                {"run_id": record.run_id, "error": str(exc)},
            )

    async def _execute_resume(
        self,
        record: _RunRecord,
        payload: AgentDecisionRequest,
    ) -> None:
        loop = asyncio.get_running_loop()

        def emit(event_name: str, data: dict[str, Any]) -> None:
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(self._push_event(record, event_name, data))
            )

        try:
            checkpointer = await self._ensure_checkpointer()
            graph = build_agent_graph(
                session_factory=self._session_factory,
                llm_client=self._llm_client,
                secret_store=self._secret_store,
                checkpointer=checkpointer,
                emit_event=emit,
            )
            config: dict[str, Any] = {"configurable": {"thread_id": record.run_id}}
            result = await graph.ainvoke(
                Command(
                    resume={
                        "decision": payload.decision,
                        "selected_log_ids": payload.selected_log_ids,
                    }
                ),
                config=config,
            )
            record.assistant_message = result.get("assistant_message")
            record.status = "completed"
            await self._push_event(
                record,
                "run_completed",
                {
                    "run_id": record.run_id,
                    "status": "completed",
                    "assistant_message": record.assistant_message,
                },
            )
        except Exception as exc:
            record.status = "failed"
            record.error = str(exc)
            await self._push_event(
                record,
                "run_failed",
                {"run_id": record.run_id, "error": str(exc)},
            )

    def _push_event_sync(self, record: _RunRecord, event_name: str, data: dict[str, Any]) -> None:
        record.events.append((event_name, data))

    async def _push_event(self, record: _RunRecord, event_name: str, data: dict[str, Any]) -> None:
        async with record.condition:
            record.events.append((event_name, data))
            record.condition.notify_all()

    @staticmethod
    def _format_sse(event_name: str, data: dict[str, Any]) -> str:
        encoded = json.dumps(data, ensure_ascii=False)
        return f"event: {event_name}\ndata: {encoded}\n\n"
