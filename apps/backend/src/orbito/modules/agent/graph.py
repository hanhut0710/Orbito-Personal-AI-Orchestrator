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

from orbito.modules.agent.llm_client import LLMClientProtocol, LLMUnavailableError
from orbito.modules.agent.schemas import AgentPlanOutput, ProposedActionSpec
from orbito.modules.agent.tools import (
    WRITE_TOOL_REGISTRY,
    execute_validated_tool,
    validate_and_classify_proposals,
)
from orbito.modules.audit.schemas import AgentApprovalStatus
from orbito.modules.audit.service import AuditService
from orbito.modules.conversations.schemas import (
    ConversationMessageCreate,
    ConversationSummaryUpdate,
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
  "summary_update": "Optional 1-2 sentence updated summary of this conversation."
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
  and other conversation summaries as supplementary context."""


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
    proposal_group_id: str | None
    staged_proposals: list[dict[str, Any]]
    requires_approval: bool
    decision: str
    selected_log_ids: list[str]
    execution_notes: list[str]
    error: str | None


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
            tasks = plan_svc.list_tasks(
                project_id=conv.project_id,
                include_archived=False,
            )
            other_summaries = conv_svc.list_active_summaries(
                exclude_conversation_id=conv.id,
                limit=10,
            )
            active_memories = mem_svc.search_active_memories(
                query=state["prompt"],
                project_id=conv.project_id,
                include_global=True,
                limit=10,
            )
            recent_messages = conv_svc.list_messages(conv.id, limit=12)

            context_payload = {
                "current_date": current_date,
                "timezone": prefs.timezone,
                "conversation": {
                    "id": conv.id,
                    "title": conv.title,
                    "goal_id": conv.goal_id,
                    "project_id": conv.project_id,
                    "summary": conv.summary,
                },
                "goals": [
                    {
                        "id": g.id,
                        "title": g.title,
                        "status": g.status,
                        "target_date": g.target_date,
                    }
                    for g in goals[:20]
                ],
                "projects": [
                    {
                        "id": p.id,
                        "goal_id": p.goal_id,
                        "title": p.title,
                        "status": p.status,
                        "priority": p.priority,
                    }
                    for p in projects[:20]
                ],
                "milestones": [
                    {
                        "id": m.id,
                        "project_id": m.project_id,
                        "title": m.title,
                        "status": m.status,
                        "target_date": m.target_date,
                    }
                    for m in milestones[:30]
                ],
                "tasks": [
                    {
                        "id": t.id,
                        "title": t.title,
                        "status": t.status,
                        "priority": t.priority,
                        "project_id": t.project_id,
                        "milestone_id": t.milestone_id,
                        "scheduled_date": t.scheduled_date,
                        "due_date": t.due_date,
                        "is_blocked": t.is_blocked_by_dependencies,
                        "blocking_task_ids": t.blocking_task_ids,
                    }
                    for t in tasks[:40]
                ],
                "other_conversation_summaries": [
                    {"id": s.id, "title": s.title, "summary": s.summary} for s in other_summaries
                ],
                "active_memories": [
                    {"id": m.id, "type": m.memory_type, "content": m.content}
                    for m in active_memories
                ],
                "recent_messages": [
                    {"role": m.role, "content": m.content} for m in recent_messages
                ],
            }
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
            "context_json": json.dumps(context_payload, ensure_ascii=False),
        }

    async def plan_and_propose(state: AgentGraphState) -> AgentGraphState:
        emit_event("status_changed", {"status": "running", "stage": "plan_and_propose"})
        user_prompt = (
            f"Workspace Context (JSON):\n{state['context_json']}\n\n"
            f"User Request:\n{state['prompt']}"
        )
        try:
            # Read API key directly from SecretStoreProtocol at call time so it is never
            # serialized into LangGraph state or persisted in `agent_checkpoints.db`.
            api_key = secret_store.get_gemini_api_key()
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
                    f"AI Engine (Google Gemini API) is currently unavailable: {exc.message} "
                    "You can continue managing goals, projects, and tasks offline."
                ),
                "staged_proposals": [],
                "requires_approval": False,
                "error": exc.message,
            }
        except OrbitoError as exc:
            return {
                "assistant_message": (
                    f"AI Engine error: {exc.message} "
                    "You can continue managing goals, projects, and tasks manually."
                ),
                "staged_proposals": [],
                "requires_approval": False,
                "error": exc.message,
            }
        except Exception as exc:
            return {
                "assistant_message": (
                    "The AI model returned an invalid structured response. "
                    "No workspace changes were made."
                ),
                "staged_proposals": [],
                "requires_approval": False,
                "error": f"Malformed model output: {exc}",
            }

        emit_event("token_delta", {"delta": plan.assistant_message})

        if not plan.proposals:
            return {
                "assistant_message": plan.assistant_message,
                "summary_update": plan.summary_update,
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
            blocked_msg = f"{plan.assistant_message}\n\n[Blocked proposal: {exc.message}]"
            return {
                "assistant_message": blocked_msg,
                "summary_update": plan.summary_update,
                "staged_proposals": [],
                "requires_approval": False,
                "error": exc.message,
            }
        except Exception as exc:
            return {
                "assistant_message": (
                    f"{plan.assistant_message}\n\n[Invalid proposal arguments: {exc}]"
                ),
                "summary_update": plan.summary_update,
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
                        "arguments": item.validated_args,
                    }
                )
            session.commit()
        finally:
            session.close()

        return {
            "assistant_message": plan.assistant_message,
            "summary_update": plan.summary_update,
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
                    notes.append(f"Rejected {tool_name}")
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
                    label = outcome.target_title or outcome.target_entity_id
                    notes.append(f"Executed {tool_name} ({label})")
                except Exception as exc:
                    session.rollback()
                    audit.update_agent_action_status(
                        log_id,
                        approval_status="failed",
                        error_message=str(exc),
                        decided_at=now,
                    )
                    session.commit()
                    emit_event(
                        "tool_finished",
                        {
                            "tool_name": tool_name,
                            "log_id": log_id,
                            "status": "failed",
                            "error": str(exc),
                        },
                    )
                    notes.append(f"Failed {tool_name}: {exc}")

            session.commit()
        finally:
            session.close()

        return {"execution_notes": notes}

    def finalize(state: AgentGraphState) -> AgentGraphState:
        session = session_factory()
        try:
            conv_svc = ConversationsService(session)
            msg_text = state.get("assistant_message") or "Done."
            notes = state.get("execution_notes") or []
            if notes:
                msg_text = f"{msg_text}\n\nExecution summary:\n- " + "\n- ".join(notes)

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
