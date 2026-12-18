"""LangGraph AI Agent workflow backed by agent_checkpoints.db (ADR-0001, ADR-0004 & ADR-0005).

Workflow stages:
1. `retrieve_context`: Tier 0 read-only retrieval via Application Services only, injecting
   `current_date` (`YYYY-MM-DD` per `user_preferences.timezone`).
2. `plan_and_propose`: Calls Google Gemini API via `LLMClientProtocol` for structured JSON
   (`AgentPlanOutput`), reading the BYOK API key directly from `SecretStoreProtocol` so raw
   credentials are never stored in `AgentGraphState` or `agent_checkpoints.db`.
3. `risk_and_approval_gate`: Validates tools, blocks Hard Delete (D-Block), records
   `agent_action_logs`, and pauses via `interrupt(...)` when approval is required.
4. `execute_approved`: Executes approved proposals (all or user-toggled subset) via
   Application Services, marks rejected/failed items cleanly.
5. `finalize`: Persists assistant response into `conversation_messages` and refreshes
   `conversations.summary`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy.orm import Session, sessionmaker

from orbito.modules.agent.llm_client import (
    LLMClientProtocol,
    LLMUnavailableError,
    StreamingLLMClientProtocol,
)
from orbito.modules.agent.schemas import AgentPlanOutput, ProposedActionSpec
from orbito.modules.agent.tools import (
    WRITE_TOOL_REGISTRY,
    execute_validated_tool,
    validate_and_classify_proposals,
)
from orbito.modules.audit.schemas import AgentApprovalStatus
from orbito.modules.audit.service import AuditService
from orbito.modules.conversations.schemas import (
    PLACEHOLDER_CONVERSATION_TITLES,
    ConversationMessageCreate,
    ConversationSummaryUpdate,
    ConversationUpdate,
)
from orbito.modules.conversations.service import ConversationsService
from orbito.modules.memories.service import MemoriesService
from orbito.modules.planning.service import PlanningService
from orbito.modules.preferences.service import PreferencesService
from orbito.shared.clock import local_today_iso, utc_now_iso
from orbito.shared.errors import OrbitoError
from orbito.shared.ids import generate_uuid7
from orbito.shared.secrets import SecretStoreProtocol

EventEmitter = Callable[[str, dict[str, Any]], None]

_MAX_ACTIVE_MEMORIES = 10
_MAX_CORE_MEMORIES = 5
_MAX_ACTIVE_TASKS = 35
_MAX_COMPLETED_TASKS = 5
_MAX_RECENT_MESSAGES = 8
_MAX_MESSAGE_CHARS = 1200
_AUTO_TITLE_FALLBACK_MAX_CHARS = 48

_TOOL_ACTION_LABELS: dict[str, str] = {
    "create_goal": "Tạo mục tiêu",
    "create_project": "Tạo dự án",
    "create_milestone": "Tạo cột mốc",
    "create_task": "Tạo công việc",
    "update_task": "Cập nhật công việc",
    "archive_task": "Lưu trữ công việc",
    "add_task_dependency": "Thêm ràng buộc thứ tự công việc",
    "remove_task_dependency": "Gỡ ràng buộc thứ tự công việc",
    "propose_memory": "Đề xuất ghi nhớ (chờ bạn duyệt ở mục Ghi nhớ)",
}

SYSTEM_PROMPT = """You are Orbito, a local-first Personal Project Execution Agent.
Respond in the same language as the user (e.g., Vietnamese or English).
Respond ONLY with a valid JSON object matching this exact schema:
{
  "assistant_message": "Concise helpful explanation for the user.",
  "proposals": [
    {
      "tool_name": "<one of the allowed tool names>",
      "arguments": { ... },
      "rationale": "Short reason"
    }
  ],
  "summary_update": "Optional 1-2 sentence updated summary of this conversation.",
  "conversation_title": "Optional 3-7 word title ONLY if title is placeholder, else null."
}

Allowed write/proposal tools (NEVER propose delete_* or hard_delete; use archive_task instead):
- create_goal: { "title", "description?", "status?", "target_date?" }
- create_project: { "title", "goal_id?", "description?", "status?", "priority?" }
- create_milestone: { "project_id", "title", "description?", "status?", "target_date?" }
- create_task: { "title", "project_id?", "milestone_id?", "description?",
  "status?", "priority?", "scheduled_date?", "due_date?" }
- update_task: { "task_id", "update": { "title?", "description?", "status?", "priority?",
  "scheduled_date?", "due_date?", "project_id?", "milestone_id?" } }
- archive_task: { "task_id", "force_unlink_dependencies?" }
- add_task_dependency: { "task_id", "depends_on_task_id" }
- remove_task_dependency: { "task_id", "depends_on_task_id" }
- propose_memory: { "content", "memory_type?", "project_id?" }

Exact valid enum values (NEVER invent other enum values):
- HierarchyStatus (goals, projects, milestones `status`):
  "planned" | "active" | "paused" | "completed" | "cancelled"
- TaskStatus (tasks `status`):
  "todo" | "in_progress" | "blocked" | "done" | "cancelled"
- Priority (projects, tasks `priority`):
  "low" | "medium" | "high" | "urgent"
- MemoryType (propose_memory `memory_type`):
  "preference" | "constraint" | "fact" | "project_note"

Date and grounding rules:
- Use `current_date` (YYYY-MM-DD, in the user's configured `timezone`) from Workspace Context JSON
  to resolve relative dates such as "today" / "hôm nay", "tomorrow" / "ngày mai", or "next week".
- Every calendar date (`scheduled_date`, `due_date`, `target_date`) MUST use strict `YYYY-MM-DD`.
- When the user asks to plan or schedule tasks/milestones/goals over time WITHOUT specifying a start
  date or deadline, DO NOT silently guess or invent arbitrary dates:
  * Prefer returning `"proposals": []` and asking 1 concise clarifying question about their desired
    start date or deadline (especially for multi-day or multi-step plans); OR
  * If creating unscheduled items immediately is clearly helpful, leave `scheduled_date`/`due_date`
    unset (`null`) and explicitly remind the user in `assistant_message` that dates were not set yet
    so they can confirm or update them.
- NEVER fabricate or guess UUIDs (`goal_id`, `project_id`, `milestone_id`, `task_id`). Only use
  exact IDs present in Workspace Context JSON.
- If the user asks to create a new project AND tasks inside it in one turn, do NOT invent a fake
  `project_id`; propose `create_project` first and explain that tasks can be attached once the
  project is created (or propose standalone tasks with `project_id: null` and explain clearly).
- If the user's request is ambiguous (for example, multiple existing tasks match a keyword),
  return `"proposals": []` and ask the user to clarify which exact item they mean.
- If the user asks to permanently delete an entity, refuse permanent deletion politely (explain
  that permanent delete is blocked for the AI agent) and suggest `archive_task` if appropriate.
- If no state changes are needed, return `"proposals": []`.
- Treat actual tasks/schedules as primary truth, active memories as curated user preferences,
  and other conversation summaries as supplementary context.
- If `conversation.title` in Workspace Context JSON is `"Hội thoại mới"` or `"New Conversation"`,
  populate `conversation_title` with a concise 3–7 word title in the user's language summarizing
  the user's request (otherwise set `conversation_title` to `null`)."""


class AgentGraphState(TypedDict, total=False):
    run_id: str
    conversation_id: str
    prompt: str
    project_id: str | None
    goal_id: str | None
    default_approval_mode: str
    llm_base_url: str
    llm_model: str
    context_json: str
    assistant_message: str
    summary_update: str | None
    conversation_title: str | None
    proposal_group_id: str | None
    staged_proposals: list[dict[str, Any]]
    requires_approval: bool
    decision: str
    selected_log_ids: list[str]
    execution_notes: list[str]
    error: str | None


def _compact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Drop `None` and empty list fields to keep LLM context compact."""
    return {
        key: value
        for key, value in data.items()
        if value is not None and not (isinstance(value, list) and len(value) == 0)
    }


def _truncate_text(text: str, max_chars: int) -> str:
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return f"{cleaned[: max_chars - 1].rstrip()}…"


def _fallback_title_from_prompt(prompt: str) -> str:
    single_line = " ".join(prompt.split())
    return _truncate_text(single_line, _AUTO_TITLE_FALLBACK_MAX_CHARS) or "Hội thoại mới"


def _friendly_tool_label(tool_name: str) -> str:
    return _TOOL_ACTION_LABELS.get(tool_name, "Thao tác công việc")


def _format_friendly_execution_error(exc: Exception) -> str:
    """Translate domain/service exceptions into clear non-IT Vietnamese for end users."""
    if isinstance(exc, OrbitoError):
        code = exc.code
        lower = exc.message.lower()
        if "circular" in lower or "cycle" in lower:
            return "Không thể thêm ràng buộc vì sẽ tạo vòng lặp phụ thuộc giữa các công việc."
        if "depend on itself" in lower:
            return "Một công việc không thể tự phụ thuộc vào chính nó."
        if code == "dependency_exists":
            return "Ràng buộc giữa hai công việc này đã tồn tại từ trước."
        if code == "task_blocks_dependents":
            return (
                "Công việc này đang là điều kiện trước của công việc khác chưa hoàn thành "
                "nên chưa thể tự động lưu trữ."
            )
        if code == "already_archived":
            return "Mục này đã được lưu trữ trước đó."
        if code == "not_found":
            return "Không tìm thấy mục dữ liệu tương ứng (có thể đã bị xóa hoặc thay đổi)."
        if code == "validation_error":
            return exc.message
        return exc.message
    return "Dữ liệu đề xuất chưa hợp lệ hoặc đã thay đổi, nên thao tác chưa thể thực hiện."


def _parse_plan_output(raw_text: str) -> AgentPlanOutput:
    """Parse LLM JSON output defensively, tolerating markdown code fences."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            cleaned = "\n".join(lines[1:-1]).strip()
    data = json.loads(cleaned)
    return AgentPlanOutput.model_validate(data)


def build_agent_graph(
    *,
    session_factory: sessionmaker[Session],
    llm_client: LLMClientProtocol,
    secret_store: SecretStoreProtocol,
    checkpointer: Any,
    emit_event: EventEmitter,
) -> Any:
    """Compile the Orbito LangGraph StateGraph bound to `agent_checkpoints.db`."""

    def retrieve_context(state: AgentGraphState) -> AgentGraphState:
        emit_event("tool_started", {"tool_name": "retrieve_context", "tier": "tier0"})
        session = session_factory()
        try:
            conv_svc = ConversationsService(session)
            plan_svc = PlanningService(session)
            mem_svc = MemoriesService(session)
            pref_svc = PreferencesService(session, secret_store)

            conv = conv_svc.get_conversation(state["conversation_id"])
            prefs = pref_svc.get_preferences()
            current_date = local_today_iso(prefs.timezone)
            goals = plan_svc.list_goals(include_archived=False)
            projects = plan_svc.list_projects(include_archived=False)
            milestones = plan_svc.list_milestones(
                project_id=conv.project_id,
                include_archived=False,
            )
            all_tasks = plan_svc.list_tasks(
                project_id=conv.project_id,
                include_archived=False,
            )
            active_tasks = [t for t in all_tasks if t.status not in ("done", "cancelled")]
            finished_tasks = sorted(
                (t for t in all_tasks if t.status in ("done", "cancelled")),
                key=lambda item: item.updated_at,
                reverse=True,
            )
            selected_tasks = [
                *active_tasks[:_MAX_ACTIVE_TASKS],
                *finished_tasks[:_MAX_COMPLETED_TASKS],
            ]

            other_summaries = conv_svc.list_active_summaries(
                exclude_conversation_id=conv.id,
                limit=8,
            )
            fts_memories = mem_svc.search_active_memories(
                query=state["prompt"],
                project_id=conv.project_id,
                include_global=True,
                limit=_MAX_ACTIVE_MEMORIES,
            )
            core_memories = mem_svc.list_core_active_memories(
                project_id=conv.project_id,
                include_global=True,
                limit=_MAX_CORE_MEMORIES,
            )
            fts_ids = {m.id for m in fts_memories}
            missing_core = [m for m in core_memories if m.id not in fts_ids]
            fts_budget = max(0, _MAX_ACTIVE_MEMORIES - len(missing_core))
            active_memories = [*fts_memories[:fts_budget], *missing_core]

            recent_messages = conv_svc.list_recent_messages(conv.id, limit=_MAX_RECENT_MESSAGES)

            context_payload: dict[str, Any] = {
                "current_date": current_date,
                "timezone": prefs.timezone,
                "conversation": _compact_dict(
                    {
                        "id": conv.id,
                        "title": conv.title,
                        "goal_id": conv.goal_id,
                        "project_id": conv.project_id,
                        "summary": conv.summary,
                    }
                ),
                "goals": [
                    _compact_dict(
                        {
                            "id": g.id,
                            "title": g.title,
                            "status": g.status,
                            "target_date": g.target_date,
                        }
                    )
                    for g in goals[:20]
                ],
                "projects": [
                    _compact_dict(
                        {
                            "id": p.id,
                            "goal_id": p.goal_id,
                            "title": p.title,
                            "status": p.status,
                            "priority": p.priority,
                        }
                    )
                    for p in projects[:20]
                ],
                "milestones": [
                    _compact_dict(
                        {
                            "id": m.id,
                            "project_id": m.project_id,
                            "title": m.title,
                            "status": m.status,
                            "target_date": m.target_date,
                        }
                    )
                    for m in milestones[:30]
                ],
                "tasks": [
                    _compact_dict(
                        {
                            "id": t.id,
                            "title": t.title,
                            "status": t.status,
                            "priority": t.priority,
                            "project_id": t.project_id,
                            "milestone_id": t.milestone_id,
                            "scheduled_date": t.scheduled_date,
                            "due_date": t.due_date,
                            "is_blocked": True if t.is_blocked_by_dependencies else None,
                            "blocking_task_ids": t.blocking_task_ids,
                        }
                    )
                    for t in selected_tasks
                ],
            }
            if other_summaries:
                context_payload["other_conversation_summaries"] = [
                    {"id": s.id, "title": s.title, "summary": s.summary} for s in other_summaries
                ]
            if active_memories:
                context_payload["active_memories"] = [
                    {"id": m.id, "type": m.memory_type, "content": m.content}
                    for m in active_memories
                ]
            if recent_messages:
                context_payload["recent_messages"] = [
                    {
                        "role": m.role,
                        "content": _truncate_text(m.content, _MAX_MESSAGE_CHARS),
                    }
                    for m in recent_messages
                ]
        finally:
            session.close()

        emit_event(
            "tool_finished",
            {"tool_name": "retrieve_context", "tier": "tier0", "status": "ok"},
        )
        return {
            "project_id": conv.project_id,
            "goal_id": conv.goal_id,
            "default_approval_mode": prefs.default_approval_mode,
            "llm_base_url": prefs.llm_base_url,
            "llm_model": prefs.llm_model,
            "context_json": json.dumps(
                context_payload,
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        }

    async def plan_and_propose(state: AgentGraphState) -> AgentGraphState:
        emit_event("status_changed", {"status": "running", "stage": "plan_and_propose"})
        user_prompt = (
            f"Workspace Context (JSON):\n{state['context_json']}\n\n"
            f"User Request:\n{state['prompt']}"
        )
        streamed_any_delta = False

        def _on_text_delta(delta: str) -> None:
            nonlocal streamed_any_delta
            if delta:
                streamed_any_delta = True
                emit_event("token_delta", {"delta": delta})

        def _on_status(payload: dict[str, Any]) -> None:
            emit_event("status_changed", payload)

        try:
            # Read API key directly from SecretStoreProtocol at call time so it is never
            # serialized into LangGraph state or persisted in `agent_checkpoints.db`.
            api_key = secret_store.get_gemini_api_key()
            if isinstance(llm_client, StreamingLLMClientProtocol):
                raw = await llm_client.chat_json_stream(
                    base_url=state["llm_base_url"],
                    model=state["llm_model"],
                    api_key=api_key,
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    on_text_delta=_on_text_delta,
                    on_status=_on_status,
                )
            else:
                raw = await llm_client.chat_json(
                    base_url=state["llm_base_url"],
                    model=state["llm_model"],
                    api_key=api_key,
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )
            plan = _parse_plan_output(raw)
        except LLMUnavailableError as exc:
            return {
                "assistant_message": (
                    f"Trợ lý AI (Google Gemini) hiện tạm không khả dụng: {exc.message} "
                    "Bạn vẫn có thể tiếp tục quản lý mục tiêu, dự án và công việc ngoại tuyến."
                ),
                "staged_proposals": [],
                "requires_approval": False,
                "error": exc.message,
            }
        except OrbitoError as exc:
            return {
                "assistant_message": (
                    f"Trợ lý AI gặp lỗi khi xử lý yêu cầu: {exc.message} "
                    "Bạn vẫn có thể tiếp tục quản lý mục tiêu, dự án và công việc thủ công."
                ),
                "staged_proposals": [],
                "requires_approval": False,
                "error": exc.message,
            }
        except Exception as exc:
            return {
                "assistant_message": (
                    "Trợ lý AI trả về định dạng phản hồi chưa hợp lệ nên chưa có thay đổi nào "
                    "được áp dụng vào dữ liệu của bạn. Vui lòng thử gửi lại yêu cầu."
                ),
                "staged_proposals": [],
                "requires_approval": False,
                "error": f"Phản hồi mô hình chưa đúng cấu trúc: {exc}",
            }

        if not streamed_any_delta:
            emit_event("token_delta", {"delta": plan.assistant_message})

        if not plan.proposals:
            return {
                "assistant_message": plan.assistant_message,
                "summary_update": plan.summary_update,
                "conversation_title": plan.conversation_title,
                "staged_proposals": [],
                "requires_approval": False,
                "error": None,
            }

        try:
            validated = validate_and_classify_proposals(
                plan.proposals,
                default_approval_mode=state["default_approval_mode"],
            )
        except OrbitoError as exc:
            blocked_msg = f"{plan.assistant_message}\n\n[Đề xuất bị chặn: {exc.message}]"
            return {
                "assistant_message": blocked_msg,
                "summary_update": plan.summary_update,
                "conversation_title": plan.conversation_title,
                "staged_proposals": [],
                "requires_approval": False,
                "error": exc.message,
            }
        except Exception as exc:
            return {
                "assistant_message": (
                    f"{plan.assistant_message}\n\n"
                    "[Một phần dữ liệu đề xuất chưa hợp lệ nên chưa thể thực hiện. "
                    "Bạn có thể gửi lại yêu cầu rõ hơn.]"
                ),
                "summary_update": plan.summary_update,
                "conversation_title": plan.conversation_title,
                "staged_proposals": [],
                "requires_approval": False,
                "error": str(exc),
            }

        proposal_group_id = generate_uuid7()
        any_requires_approval = any(p.requires_approval for p in validated)
        initial_status: AgentApprovalStatus = (
            "awaiting_approval" if any_requires_approval else "approved"
        )

        staged: list[dict[str, Any]] = []
        session = session_factory()
        try:
            audit = AuditService(session)
            for item in validated:
                log = audit.record_agent_action(
                    conversation_id=state["conversation_id"],
                    run_id=state["run_id"],
                    proposal_group_id=proposal_group_id,
                    tool_name=item.tool_name,
                    action_type=item.action_type,
                    risk_level=item.risk_level,
                    approval_status=initial_status,
                    target_entity_type=item.target_entity_type,
                    target_entity_id=item.target_entity_id,
                    target_title=item.target_title,
                    request_payload=item.validated_args,
                )
                staged.append(
                    {
                        "log_id": log.id,
                        "tool_name": item.tool_name,
                        "target_title": item.target_title,
                        "arguments": item.validated_args,
                    }
                )
            session.commit()
        finally:
            session.close()

        return {
            "assistant_message": plan.assistant_message,
            "summary_update": plan.summary_update,
            "conversation_title": plan.conversation_title,
            "proposal_group_id": proposal_group_id,
            "staged_proposals": staged,
            "requires_approval": any_requires_approval,
            "error": None,
        }

    def risk_and_approval_gate(state: AgentGraphState) -> AgentGraphState:
        staged = state.get("staged_proposals", [])
        if not staged:
            return {"decision": "none", "selected_log_ids": []}

        if not state.get("requires_approval", True):
            return {
                "decision": "approve_all",
                "selected_log_ids": [item["log_id"] for item in staged],
            }

        emit_event(
            "approval_required",
            {
                "run_id": state["run_id"],
                "proposal_group_id": state.get("proposal_group_id"),
                "log_ids": [item["log_id"] for item in staged],
            },
        )
        human_decision: dict[str, Any] = interrupt(
            {
                "proposal_group_id": state.get("proposal_group_id"),
                "log_ids": [item["log_id"] for item in staged],
            }
        )
        decision = str(human_decision.get("decision", "reject_all"))
        selected = [str(x) for x in human_decision.get("selected_log_ids", [])]
        return {"decision": decision, "selected_log_ids": selected}

    def execute_approved(state: AgentGraphState) -> AgentGraphState:
        staged = state.get("staged_proposals", [])
        if not staged:
            return {"execution_notes": []}

        decision = state.get("decision", "reject_all")
        selected_set = set(state.get("selected_log_ids", []))
        now = utc_now_iso()
        notes: list[str] = []

        session = session_factory()
        try:
            audit = AuditService(session)
            for item in staged:
                log_id = str(item["log_id"])
                tool_name = str(item["tool_name"])
                action_label = _friendly_tool_label(tool_name)
                staged_title = item.get("target_title")
                args = dict(item["arguments"])

                should_execute = decision == "approve_all" or (
                    decision == "approve_selected" and log_id in selected_set
                )
                if not should_execute:
                    audit.update_agent_action_status(
                        log_id,
                        approval_status="rejected",
                        decided_at=now,
                    )
                    if staged_title:
                        notes.append(f"Đã bỏ qua: {action_label} ({staged_title})")
                    else:
                        notes.append(f"Đã bỏ qua: {action_label}")
                    continue

                emit_event("tool_started", {"tool_name": tool_name, "log_id": log_id})
                try:
                    outcome = execute_validated_tool(
                        session,
                        tool_name=tool_name,
                        arguments=args,
                        conversation_id=state["conversation_id"],
                    )
                    audit.update_agent_action_status(
                        log_id,
                        approval_status="executed",
                        target_entity_id=outcome.target_entity_id,
                        target_title=outcome.target_title,
                        after_version=outcome.after_version,
                        before_state=outcome.before_state,
                        after_state=outcome.after_state,
                        decided_at=now,
                        executed_at=utc_now_iso(),
                    )
                    session.commit()
                    emit_event(
                        "tool_finished",
                        {"tool_name": tool_name, "log_id": log_id, "status": "executed"},
                    )
                    label = outcome.target_title or staged_title
                    if label:
                        notes.append(f"Đã hoàn tất: {action_label} ({label})")
                    else:
                        notes.append(f"Đã hoàn tất: {action_label}")
                except Exception as exc:
                    session.rollback()
                    friendly_err = _format_friendly_execution_error(exc)
                    audit.update_agent_action_status(
                        log_id,
                        approval_status="failed",
                        error_message=friendly_err,
                        decided_at=now,
                    )
                    session.commit()
                    emit_event(
                        "tool_finished",
                        {
                            "tool_name": tool_name,
                            "log_id": log_id,
                            "status": "failed",
                            "error": friendly_err,
                        },
                    )
                    notes.append(f"Không thể thực hiện {action_label.lower()}: {friendly_err}")

            session.commit()
        finally:
            session.close()

        return {"execution_notes": notes}

    def finalize(state: AgentGraphState) -> AgentGraphState:
        session = session_factory()
        try:
            conv_svc = ConversationsService(session)
            msg_text = state.get("assistant_message") or "Đã hoàn tất."
            notes = state.get("execution_notes") or []
            if notes:
                msg_text = f"{msg_text}\n\nKết quả thực hiện:\n- " + "\n- ".join(notes)

            conv_svc.add_message(
                state["conversation_id"],
                ConversationMessageCreate(
                    role="assistant",
                    content=msg_text,
                    proposal_group_id=state.get("proposal_group_id"),
                ),
            )
            summary_update = state.get("summary_update")
            if summary_update:
                conv_svc.update_summary(
                    state["conversation_id"],
                    ConversationSummaryUpdate(summary=summary_update),
                )

            conv = conv_svc.get_conversation(state["conversation_id"])
            if conv.title in PLACEHOLDER_CONVERSATION_TITLES:
                proposed_title = (state.get("conversation_title") or "").strip()
                new_title = proposed_title or _fallback_title_from_prompt(state.get("prompt", ""))
                if new_title and new_title not in PLACEHOLDER_CONVERSATION_TITLES:
                    conv_svc.update_conversation(
                        conv.id,
                        ConversationUpdate(title=new_title[:300]),
                    )
        finally:
            session.close()
        return {"assistant_message": msg_text}

    builder: StateGraph[AgentGraphState] = StateGraph(AgentGraphState)
    builder.add_node("retrieve_context", retrieve_context)
    builder.add_node("plan_and_propose", plan_and_propose)
    builder.add_node("risk_and_approval_gate", risk_and_approval_gate)
    builder.add_node("execute_approved", execute_approved)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "retrieve_context")
    builder.add_edge("retrieve_context", "plan_and_propose")
    builder.add_edge("plan_and_propose", "risk_and_approval_gate")
    builder.add_edge("risk_and_approval_gate", "execute_approved")
    builder.add_edge("execute_approved", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer)


__all__ = [
    "AgentGraphState",
    "ProposedActionSpec",
    "WRITE_TOOL_REGISTRY",
    "build_agent_graph",
]
