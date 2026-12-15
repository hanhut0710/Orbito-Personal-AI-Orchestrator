# Orbito — Product Requirements

> **Document Status**: **Confirmed MVP Requirements** (aligned with [ADR-0001](../architecture/decisions/0001-database-domain-schema-and-undo.md) through [ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md); Phase 4.5 ADR-0005 migration complete)  
> Requirements below distinguish **Confirmed**, **Proposed**, **Unresolved**, and **Future** items.

---

## 1. Confirmed Requirements

### 1.1 Domain Capabilities (Confirmed)
Orbito's MVP domain model (`orbito.db`, 11 tables — see [`docs/database/erd.md`](../database/erd.md)) supports:

- **Goals**: High-level personal objectives (`planned`, `active`, `paused`, `completed`, `cancelled`).
- **Projects**: Structured initiatives optionally aligned with a Goal (`goal_id` nullable), with `priority` (`low`, `medium`, `high`, `urgent`).
- **Milestones**: Checkpoints strictly inside a Project (`project_id` required).
- **Tasks**: Actionable work items supporting three hierarchy modes: standalone/inbox (`project_id IS NULL`), direct project task (`project_id` set, `milestone_id IS NULL`), or milestone task (`milestone_id` + matching `project_id`), plus daily scheduling via `scheduled_date` / `due_date` and statuses (`todo`, `in_progress`, `blocked` for manual external blockers, `done`, `cancelled`).
- **Task Dependencies**: Directed Finish-to-Start blocking graph (`depends_on`), supporting cross-project and standalone links with mandatory DAG cycle prevention and dynamically computed `is_blocked_by_dependencies`.
- **Archive & Controlled Deletion**: Archive-first lifecycle (`archived_at` separated from `status`); `ON DELETE RESTRICT` when deleting a Goal, Project, or Milestone with children; warning + explicit confirmation required when archiving a task that blocks unfinished downstream tasks.
- **User Preferences & Secret Management**: Singleton typed local settings (`llm_base_url`, `llm_model` defaulting to `gemini-3.5-flash-lite`, timezone, work hours, `default_approval_mode`). The user's Google Gemini API key (BYOK) is stored securely in Windows Credential Manager via `keyring`—never in SQLite or raw REST responses ([ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md)).
- **Conversations & Conversation Messages**: Persistent dialogue threads with explicit message history, optional Exclusive Arc link to a single Goal or Project (`ON DELETE SET NULL`), and per-conversation `summary` for cross-thread agent awareness.
- **Memories (Human-in-the-Loop)**: Curated long-term context optionally scoped to a `project_id` (or global when `NULL`). Agent-proposed memories start as `pending_review` and only enter active retrieval after explicit user approval.
- **Split Audit Logs & Scoped Reversible Undo (MVP)**: Separate `user_action_logs` and `agent_action_logs`, both supporting one-click Undo in MVP for reversible actions (`create`, `update`, `archive`, `unarchive`, `add_dep`, `remove_dep`, and batched agent proposals) protected by entity `version` checks. `Hard Delete` is explicitly not undoable.

### 1.2 AI Execution & Safety Capabilities (Confirmed)
The AI agent must support:
1. **Intent Understanding**: Interpret natural-language user requests.
2. **Context Retrieval**: Fetch relevant goals, projects, milestones, tasks, `conversations.summary`, preferences, and active `memories` (via structured filters + SQLite FTS5 in MVP) strictly through Application Services.
3. **Planning Assistance**: Break goals/projects into milestones, tasks, and dependencies while checking actual `tasks` schedules to avoid conflicts.
4. **Action Proposal & Risk Gating**:
   - Tier 0 (Read-Only): automatic.
   - Tier 1 (Single Low-Risk Additive Write): requires approval by default, with an opt-in setting in `user_preferences` to auto-approve *(except `memories`, which always require human approval)*.
   - Tier 2 (Modifying / Bulk / Archive / Dependency Unlink): always requires user approval.
   - Tier 3 (`Hard Delete`): **blocked from Agent tools in MVP (`D-Block`)**; Agent may only propose `Archive`.
5. **Batch Approval UX (`G-A`)**: Multi-step proposals support **Approve All**, **Reject All**, and **Toggle Individual Items** (with dependency checks when deselecting parent items).
6. **Streaming & Resilient Execution**: Stream progress/tokens via REST + SSE (`run_id`) with cancellation support and persistent `awaiting_approval` state across UI reloads.
7. **Progress Tracking**: Summarize status, blockers, and progress rollups against milestones, projects, and goals.

### 1.3 Non-Functional Requirements (Confirmed)
- **Local-First Ownership & Offline Workspace**: All user domain data lives locally in SQLite (`orbito.db`), and all manual project execution workflows operate **100% offline** (Windows prioritized first). AI Agent execution uses the Google Gemini API (BYOK) when online and configured ([ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md)).
- **Safety, Secret Hygiene & Data Integrity**: Transactional mutations, Pydantic validation, local IPC session token auth, OS-native Windows Credential Manager storage for the Gemini API key, clear privacy disclosure before sending context to Gemini, and human-in-the-loop approval gates.
- **Product-Grade UX**: Direct deterministic UI management coexists cleanly with AI-assisted workflows; manual workspace remains 100% functional if offline, unconfigured, or rate-limited by the Gemini API.
- **Maintainability**: Modular Monolith on the confirmed stack (Tauri 2, React + TypeScript, FastAPI, SQLAlchemy 2, Alembic, SQLite, Pydantic, LangGraph, Google Gemini API via `httpx`, `keyring`).

---

## 2. Proposed MVP UI Workflows

> *Recommended MVP user flows to refine during Phase 3 & Phase 4 UI design.*

- **Manual Workspace Views**: Goals/Projects hierarchy explorer, Milestone & Task lists, Standalone/Inbox view, Today/Daily Execution view (driven by `scheduled_date` / `due_date`), Dependency inspector, and User Preferences settings.
- **Interactive Agent Panel**: Conversation list (global or scoped to a Goal/Project), real-time SSE streaming progress + Cancel button, Proposal Review Cards (Approve All / Reject All / Toggle Checklist), and Memory Review queue (`pending_review`).
- **Audit & Undo Controls**: Separate views or tabs for `agent_action_logs` and `user_action_logs` with one-click Undo buttons on eligible actions and clear conflict messages when newer edits exist.
- **Operational Resilience**: Clear Gemini API connection/configuration status indicator (including missing key, invalid key, rate-limit, and offline states), secure API key input/removal in Preferences with privacy notice, and deterministic startup readiness check between Tauri and FastAPI.

---

## 3. Resolved & Remaining Product Questions

- **Resolved (ADR-0005)**: Baseline LLM runtime moved from local Ollama to **Google Gemini API (BYOK)** with default model `gemini-3.5-flash-lite` and API key stored in Windows Credential Manager.
- **Implemented (Phase 3)**: Today Execution Dashboard is the default launch view; Hierarchy displays rollup progress bars across Goals, Projects, and Milestones.

---

## 4. Future Considerations

- Inline per-field editing inside Proposal Review Cards prior to approval.
- Semantic vector search for `memories` (upgrading from MVP SQLite FTS5).
- Recurring tasks, time estimates, time blocking, and focus timers.
- Multi-device sync, cloud backup, and Cloud Identity login (Option A).
- Plugin/tool extensibility for external integrations (calendar, Git/issue trackers, notifications).
- Automated proactive nudges or scheduled daily reviews.
