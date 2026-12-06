# Orbito — Product Requirements

> **Document Status**: Initial Requirements Baseline  
> Every requirement below is categorized as **Confirmed**, **Proposed**, **Unresolved**, or **Future** to prevent scope creep and undocumented assumptions.

---

## 1. Confirmed Requirements

### 1.1 Domain Capabilities (Confirmed)
Orbito's initial domain model must support managing the following core concepts (exact schemas remain to be finalized in [`docs/database/erd.md`](../database/erd.md)):

- **Goals**: High-level personal objectives.
- **Projects**: Structured initiatives aligned with goals.
- **Milestones**: Checkpoints within projects that group deliverables and track progress.
- **Tasks**: Actionable daily/execution work items.
- **Task Dependencies**: Sequencing or blocking relationships between tasks.
- **User Preferences**: Local user configuration and workflow preferences.
- **Conversations**: Persistent interaction threads between the user and the AI agent.
- **Memories**: Contextual information retained to improve future planning and assistance.
- **Action Logs**: Auditable records of significant operations, especially AI-proposed and executed actions.

### 1.2 AI Execution Capabilities (Confirmed)
The AI agent must support six core behaviors:
1. **Intent Understanding**: Interpret user requests in natural language.
2. **Context Retrieval**: Fetch relevant goals, projects, milestones, tasks, preferences, and memories via application services.
3. **Planning Assistance**: Help break goals/projects into milestones, tasks, and dependencies.
4. **Action Proposal**: Produce explicit, validated action proposals rather than opaque side effects.
5. **Approved Execution**: Execute approved actions strictly via `Agent → Tools → Application Services → Persistence Layer → SQLite`.
6. **Progress Tracking**: Summarize status, blockers, and progress against milestones and goals.

### 1.3 Non-Functional Requirements (Confirmed)
- **Local-First Usability**: Core functionality must operate without cloud dependencies.
- **Safety & Data Integrity**: All mutations require validation; risky or sensitive agent actions require explicit risk assessment and user approval.
- **Product-Grade UX**: Direct deterministic UI management must coexist cleanly with AI-assisted workflows.
- **Maintainability**: Built as a clean modular monolith on the confirmed stack (Tauri 2, React + TypeScript, FastAPI, SQLAlchemy 2, Alembic, SQLite, Pydantic, LangGraph, Ollama).

---

## 2. Proposed MVP Functional Requirements

> *Proposed requirements below represent a recommended MVP boundary and require human review before implementation begins.*

### 2.1 Manual Workspace Operations (Proposed)
- Create, read, update, archive/delete Goals, Projects, Milestones, and Tasks through the React UI.
- Link and inspect Task Dependencies, with cycle prevention enforced in the Application Service layer.
- View progress rollups from Tasks → Milestones → Projects → Goals.
- Configure basic User Preferences (e.g., active Ollama model, working hours, default approval posture).

### 2.2 AI Agent Workflows (Proposed)
- **Interactive Planning Session**: User describes an objective; agent retrieves existing context and proposes a structured plan (project/milestones/tasks) for review.
- **Proposal Review Card**: UI displays exact proposed changes (create/update/reschedule/link) with clear risk indicator and **Approve / Reject / Edit** controls.
- **Daily Check-In & Progress Review**: Agent summarizes overdue items, blocked tasks (via dependencies), and suggested next actions.
- **Audit Trail View**: User can inspect `Action Logs` to see what the agent proposed, what was approved or rejected, and what changed.

### 2.3 Operational Resilience (Proposed)
- Graceful degradation when Ollama is stopped or unreachable: all manual CRUD and progress views remain fully functional, while the UI displays clear Ollama connection status.
- Deterministic startup health check between Tauri, the local FastAPI backend, and SQLite.

---

## 3. Unresolved Questions

These product decisions must be resolved with the user prior to detailed UI/API design:

1. **Orphan Entities**: Can a `Task` exist without a `Milestone` or `Project` (e.g., a quick inbox/daily task), or must every task belong to the full `Goal → Project → Milestone → Task` hierarchy?
2. **Status & Priority Taxonomy**: What exact statuses (e.g., `todo`, `in_progress`, `blocked`, `done`, `archived`) and priority levels are desired?
3. **Scheduling Model**: Should tasks support start dates, due dates, time estimates, and recurrence in MVP, or start with simple due dates only?
4. **Approval Granularity**: When the agent proposes a multi-step plan (e.g., 1 milestone + 6 tasks), should the user approve the batch as a whole, toggle individual items, or edit fields inline before execution?
5. **Memory Creation Policy**: Should the agent ask before storing a new `Memory`, or store candidate memories automatically with a review/delete UI?
6. **Undo / Rollback Expectations**: Should MVP support one-click undo for executed agent actions using `Action Logs`, or treat `Action Logs` as read-only audit records initially?

---

## 4. Future Considerations

- Recurring tasks, time blocking, and Pomodoro/focus timers.
- Semantic/vector search over memories and conversations (if simple SQLite full-text search proves insufficient).
- Multi-device sync, cloud backup, and Cloud Identity login (Option A).
- Plugin/tool extensibility for external tools (calendar, email, GitHub/Linear, local files).
- Automated proactive nudges or scheduled daily reviews.
