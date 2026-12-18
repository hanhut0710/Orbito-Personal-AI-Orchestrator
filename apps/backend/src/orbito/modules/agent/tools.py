"""Typed Agent Tool Registry, Risk Classification, and Service-Only Execution (ADR-0004).

Hard architectural invariants enforced here:
1. Agent tools NEVER import SQLAlchemy models or repositories directly; every operation goes
   through PlanningService, MemoriesService, ConversationsService, or PreferencesService.
2. Tier 3 (`Hard Delete`) is strictly blocked in MVP (`D-Block`): no delete_* tool exists.
3. `propose_memory` ALWAYS creates `status = 'pending_review'` (Human-in-the-Loop).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from orbito.modules.agent.schemas import ProposedActionSpec
from orbito.modules.audit.schemas import AgentRiskLevel
from orbito.modules.memories.schemas import MemoryCreate
from orbito.modules.memories.service import MemoriesService
from orbito.modules.planning.schemas import (
    GoalCreate,
    MilestoneCreate,
    ProjectCreate,
    TaskCreate,
    TaskUpdate,
)
from orbito.modules.planning.service import PlanningService
from orbito.shared.errors import ValidationError


class UpdateTaskToolArgs(BaseModel):
    task_id: str
    update: TaskUpdate


class ArchiveTaskToolArgs(BaseModel):
    task_id: str
    force_unlink_dependencies: bool = False


class DependencyToolArgs(BaseModel):
    task_id: str
    depends_on_task_id: str


@dataclass(frozen=True)
class ToolMetadata:
    name: str
    action_type: str
    target_entity_type: str
    base_risk: AgentRiskLevel
    args_model: type[BaseModel]
    always_requires_approval: bool = False


# Registered MVP write/proposal tools (strictly NO Hard Delete tools per D-Block).
WRITE_TOOL_REGISTRY: dict[str, ToolMetadata] = {
    "create_goal": ToolMetadata(
        name="create_goal",
        action_type="create",
        target_entity_type="goal",
        base_risk="tier1",
        args_model=GoalCreate,
    ),
    "create_project": ToolMetadata(
        name="create_project",
        action_type="create",
        target_entity_type="project",
        base_risk="tier1",
        args_model=ProjectCreate,
    ),
    "create_milestone": ToolMetadata(
        name="create_milestone",
        action_type="create",
        target_entity_type="milestone",
        base_risk="tier1",
        args_model=MilestoneCreate,
    ),
    "create_task": ToolMetadata(
        name="create_task",
        action_type="create",
        target_entity_type="task",
        base_risk="tier1",
        args_model=TaskCreate,
    ),
    "update_task": ToolMetadata(
        name="update_task",
        action_type="update",
        target_entity_type="task",
        base_risk="tier2",
        args_model=UpdateTaskToolArgs,
        always_requires_approval=True,
    ),
    "archive_task": ToolMetadata(
        name="archive_task",
        action_type="archive",
        target_entity_type="task",
        base_risk="tier2",
        args_model=ArchiveTaskToolArgs,
        always_requires_approval=True,
    ),
    "add_task_dependency": ToolMetadata(
        name="add_task_dependency",
        action_type="add_dep",
        target_entity_type="task_dependency",
        base_risk="tier1",
        args_model=DependencyToolArgs,
    ),
    "remove_task_dependency": ToolMetadata(
        name="remove_task_dependency",
        action_type="remove_dep",
        target_entity_type="task_dependency",
        base_risk="tier2",
        args_model=DependencyToolArgs,
        always_requires_approval=True,
    ),
    "propose_memory": ToolMetadata(
        name="propose_memory",
        action_type="create",
        target_entity_type="memory",
        base_risk="tier1",
        args_model=MemoryCreate,
        always_requires_approval=True,
    ),
}


@dataclass(frozen=True)
class ValidatedProposal:
    tool_name: str
    action_type: str
    target_entity_type: str
    target_entity_id: str | None
    target_title: str | None
    risk_level: AgentRiskLevel
    validated_args: dict[str, Any]
    requires_approval: bool


@dataclass(frozen=True)
class ExecutionOutcome:
    target_entity_id: str
    target_title: str | None
    after_version: int | None
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None


def validate_and_classify_proposals(
    proposals: list[ProposedActionSpec],
    *,
    default_approval_mode: str,
) -> list[ValidatedProposal]:
    """Validate LLM proposals against Pydantic schemas and classify risk per ADR-0004."""
    is_bulk = len(proposals) > 1
    results: list[ValidatedProposal] = []

    for spec in proposals:
        if spec.tool_name.startswith("delete_") or "hard_delete" in spec.tool_name:
            raise ValidationError(
                "Thao tác xóa vĩnh viễn bị khóa đối với Trợ lý AI (chính sách D-Block). "
                "Vui lòng dùng lưu trữ (archive_task) hoặc tự xóa trong giao diện.",
                details={"tool_name": spec.tool_name},
            )
        meta = WRITE_TOOL_REGISTRY.get(spec.tool_name)
        if meta is None:
            raise ValidationError(
                f"Trợ lý AI đề xuất thao tác chưa được hỗ trợ ('{spec.tool_name}').",
                details={"tool_name": spec.tool_name},
            )

        # Support flat update_task arguments cleanly if LLM passes task_id alongside task fields.
        raw_args = dict(spec.arguments)
        if spec.tool_name == "update_task" and "update" not in raw_args:
            task_id = raw_args.pop("task_id", None)
            raw_args = {"task_id": task_id, "update": raw_args}

        parsed = meta.args_model.model_validate(raw_args)
        dumped = parsed.model_dump(exclude_unset=True)

        risk_level: AgentRiskLevel = "tier2" if is_bulk else meta.base_risk
        requires_approval = (
            meta.always_requires_approval
            or risk_level == "tier2"
            or default_approval_mode != "auto_tier1"
        )

        target_entity_id: str | None = None
        target_title: str | None = None
        if "task_id" in dumped:
            target_entity_id = str(dumped["task_id"])
        if "title" in dumped:
            target_title = str(dumped["title"])
        elif "content" in dumped:
            target_title = str(dumped["content"])[:80]

        results.append(
            ValidatedProposal(
                tool_name=meta.name,
                action_type=meta.action_type,
                target_entity_type=meta.target_entity_type,
                target_entity_id=target_entity_id,
                target_title=target_title,
                risk_level=risk_level,
                validated_args=dumped,
                requires_approval=requires_approval,
            )
        )

    return results


def execute_validated_tool(
    session: Session,
    *,
    tool_name: str,
    arguments: dict[str, Any],
    conversation_id: str | None = None,
) -> ExecutionOutcome:
    """Execute one approved tool strictly through Application Services (never raw SQLite)."""
    planning = PlanningService(session, record_user_log=False)
    memories = MemoriesService(session)

    if tool_name == "create_goal":
        created = planning.create_goal(GoalCreate.model_validate(arguments))
        return ExecutionOutcome(
            target_entity_id=created.id,
            target_title=created.title,
            after_version=created.version,
            before_state=None,
            after_state=created.model_dump(),
        )

    if tool_name == "create_project":
        created_p = planning.create_project(ProjectCreate.model_validate(arguments))
        return ExecutionOutcome(
            target_entity_id=created_p.id,
            target_title=created_p.title,
            after_version=created_p.version,
            before_state=None,
            after_state=created_p.model_dump(),
        )

    if tool_name == "create_milestone":
        created_m = planning.create_milestone(MilestoneCreate.model_validate(arguments))
        return ExecutionOutcome(
            target_entity_id=created_m.id,
            target_title=created_m.title,
            after_version=created_m.version,
            before_state=None,
            after_state=created_m.model_dump(),
        )

    if tool_name == "create_task":
        created_t = planning.create_task(TaskCreate.model_validate(arguments))
        return ExecutionOutcome(
            target_entity_id=created_t.id,
            target_title=created_t.title,
            after_version=created_t.version,
            before_state=None,
            after_state=created_t.model_dump(),
        )

    if tool_name == "update_task":
        parsed_u = UpdateTaskToolArgs.model_validate(arguments)
        before_t = planning.get_task(parsed_u.task_id)
        updated_t = planning.update_task(parsed_u.task_id, parsed_u.update)
        return ExecutionOutcome(
            target_entity_id=updated_t.id,
            target_title=updated_t.title,
            after_version=updated_t.version,
            before_state=before_t.model_dump(),
            after_state=updated_t.model_dump(),
        )

    if tool_name == "archive_task":
        parsed_a = ArchiveTaskToolArgs.model_validate(arguments)
        before_a = planning.get_task(parsed_a.task_id)
        archived_t = planning.archive_task(
            parsed_a.task_id,
            force_unlink_dependencies=parsed_a.force_unlink_dependencies,
        )
        return ExecutionOutcome(
            target_entity_id=archived_t.id,
            target_title=archived_t.title,
            after_version=archived_t.version,
            before_state=before_a.model_dump(),
            after_state=archived_t.model_dump(),
        )

    if tool_name == "add_task_dependency":
        parsed_d = DependencyToolArgs.model_validate(arguments)
        task_info = planning.get_task(parsed_d.task_id)
        prereq_info = planning.get_task(parsed_d.depends_on_task_id)
        dep = planning.add_task_dependency(parsed_d.task_id, parsed_d.depends_on_task_id)
        return ExecutionOutcome(
            target_entity_id=dep.task_id,
            target_title=f"{task_info.title} -> {prereq_info.title}",
            after_version=None,
            before_state=None,
            after_state={"task_id": dep.task_id, "depends_on_task_id": dep.depends_on_task_id},
        )

    if tool_name == "remove_task_dependency":
        parsed_r = DependencyToolArgs.model_validate(arguments)
        task_info = planning.get_task(parsed_r.task_id)
        prereq_info = planning.get_task(parsed_r.depends_on_task_id)
        planning.remove_task_dependency(parsed_r.task_id, parsed_r.depends_on_task_id)
        return ExecutionOutcome(
            target_entity_id=parsed_r.task_id,
            target_title=f"{task_info.title} -> {prereq_info.title}",
            after_version=None,
            before_state={
                "task_id": parsed_r.task_id,
                "depends_on_task_id": parsed_r.depends_on_task_id,
            },
            after_state=None,
        )

    if tool_name == "propose_memory":
        mem_args = dict(arguments)
        if conversation_id is not None and not mem_args.get("source_conversation_id"):
            mem_args["source_conversation_id"] = conversation_id
        # Always creates `pending_review` (strict Human-in-the-Loop per ADR-0001).
        proposed = memories.propose_memory(MemoryCreate.model_validate(mem_args))
        return ExecutionOutcome(
            target_entity_id=proposed.id,
            target_title=proposed.content[:80],
            after_version=None,
            before_state=None,
            after_state=proposed.model_dump(),
        )

    raise ValidationError(f"Unsupported tool '{tool_name}'.")


class ToolListSpec(BaseModel):
    """Helper summary of allowed tools injected into the LLM system prompt."""

    tools: list[str] = Field(default_factory=lambda: sorted(WRITE_TOOL_REGISTRY.keys()))
