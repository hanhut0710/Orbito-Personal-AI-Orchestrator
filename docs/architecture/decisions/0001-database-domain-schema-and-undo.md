# ADR-0001: MVP Database Domain Schema, Integrity Constraints, and Scoped Reversible Undo

- **Status**: Confirmed *(Partially amended by [ADR-0005](./0005-gemini-api-llm-runtime-and-credential-storage.md) for `user_preferences` LLM fields)*
- **Date**: 2026-12-12
- **Decision Makers**: Project Owner (User) & Architecture Review

## Context

Orbito is a local-first desktop Personal Project Execution Agent using SQLite, SQLAlchemy 2, Alembic, and LangGraph + Ollama. Before scaffolding Phase 2 persistence models and migrations, we needed to resolve foundational domain schema questions from `docs/database/erd.md`: hierarchy strictness, deletion lifecycle, task dependency semantics, conversation & LangGraph checkpointer boundaries, memory governance, audit logging, Undo scope, and identifier/type conventions.

## Options Considered

1. **Hierarchy & Daily Execution**:
   - *Strict 4-level hierarchy* (`Goal → Project → Milestone → Task` all `NOT NULL`): clean schema, but high friction for daily standalone tasks and forces local LLMs to invent dummy Goals/Milestones.
   - *Boolean `is_daily_task` + nullable `project_id`*: introduces redundant/conflicting 2×2 state with `project_id`, semantic ambiguity for Ollama (standalone vs. today vs. recurring), and stale boolean flags across days.
   - *Orthogonal 2-axis design (Chosen)*: nullable `projects.goal_id`, nullable `tasks.project_id` & `tasks.milestone_id` (protected by Composite FK), plus `scheduled_date`/`due_date` for daily execution.
2. **Deletion Lifecycle**:
   - *Hard Delete + Cascade everywhere*: high irreversible data-loss risk in a local-first app without cloud backups.
   - *Full Soft Delete (`deleted_at`) everywhere*: leaks deleted rows into queries/LLM context if filters are missed and breaks native SQLite FK/UNIQUE cleanliness.
   - *Archive-first + Controlled Hard Delete with `ON DELETE RESTRICT` (Chosen)*: clean native constraints, avoids SQLite `SET NULL` pitfalls on composite FKs, and prevents accidental cascading loss.
3. **Conversations & LangGraph Checkpointer**:
   - *Single SQLite file + reading UI history from LangGraph checkpointer*: couples UI to LangGraph internals and risks Alembic autogenerate conflicts + write-lock contention.
   - *Dedicated `conversation_messages` table + separate `agent_checkpoints.db` (Chosen)*: clean separation between domain history and LangGraph runtime state.
4. **Audit Logs & Undo**:
   - *Single `action_logs` table, audit-only in MVP* vs. *Split `user_action_logs` / `agent_action_logs` + Scoped Reversible Undo in MVP (Chosen)*.

## Decision

We adopt the following confirmed MVP database and domain architecture:

1. **Two Local SQLite Files**:
   - `orbito.db`: Contains all 11 domain tables managed exclusively by SQLAlchemy 2 + Alembic (`PRAGMA foreign_keys = ON`, WAL mode evaluated during Phase 2).
   - `agent_checkpoints.db`: Dedicated SQLite file managed by LangGraph's checkpointer, loosely linked via `thread_id = conversation_id`.
2. **Flexible Core Hierarchy & Composite FK Integrity**:
   - `projects.goal_id` is nullable.
   - `milestones.project_id` is `NOT NULL`, with `UNIQUE(id, project_id)`.
   - `tasks.project_id` and `tasks.milestone_id` are nullable. When `milestone_id IS NOT NULL`, `project_id` MUST be `NOT NULL` and match `milestones.project_id`, enforced via a SQLite Composite Foreign Key `(milestone_id, project_id) REFERENCES milestones(id, project_id)` plus Application Service invariants.
   - No `is_daily_task` boolean column. Standalone/inbox tasks are identified strictly by `project_id IS NULL`; daily execution is driven by `scheduled_date` / `due_date`.
3. **Archive-First & `ON DELETE RESTRICT` Lifecycle**:
   - Separate `archived_at` (nullable UTC timestamp) from `status` so unarchiving or undoing restores the prior status intact.
   - Parent-to-child hierarchy edges (`goals → projects`, `projects → milestones`, `projects → tasks`, `milestones → tasks`) enforce `ON DELETE RESTRICT`: deleting a parent with existing children is blocked until children are moved, unlinked, or deleted.
   - Deleting a `Task` cascades its edges in `task_dependencies` (`ON DELETE CASCADE`).
4. **Strict Blocking DAG for `task_dependencies`**:
   - Single directed relationship `depends_on` (Finish-to-Start), Composite PK `(task_id, depends_on_task_id)`, `CHECK (task_id != depends_on_task_id)`.
   - Cross-project and standalone task dependencies are allowed.
   - Cycle detection (DAG enforcement) is mandatory in Application Services.
   - `is_blocked_by_dependencies` is computed dynamically (not stored).
   - Archiving a task that blocks unfinished downstream tasks triggers a warning listing affected tasks and requires explicit user confirmation before archiving and unlinking those dependency edges in one transaction.
5. **`conversations`, `conversation_messages`, and Cross-Conversation Summaries**:
   - Add explicit `conversation_messages` table (`ON DELETE CASCADE` from `conversations`).
   - `conversations` supports an Exclusive Arc to at most one `goal_id` or `project_id` (`CHECK (NOT (goal_id IS NOT NULL AND project_id IS NOT NULL))`, both `ON DELETE SET NULL`).
   - `conversations` stores `summary` and `summary_updated_at` so agents in other conversations can read concise cross-thread context to avoid scheduling conflicts (with `tasks` remaining the primary source of truth for actual schedules).
6. **Human-in-the-Loop `memories`**:
   - Agent-proposed memories start as `pending_review` and only enter active retrieval after explicit user approval (`active`), with user edit/archive controls.
   - `memories.project_id` is nullable (`ON DELETE SET NULL`) to support both project-scoped and global user memories; `source_conversation_id` is nullable (`ON DELETE SET NULL`).
7. **Split Audit Logs & Scoped Reversible Undo in MVP**:
   - Split audit storage into `user_action_logs` and `agent_action_logs` (with `proposal_group_id` for batched agent proposals).
   - Core mutable domain entities (`goals`, `projects`, `milestones`, `tasks`) carry an integer `version` column incremented on every mutation.
   - Both log tables record `before_state`, `after_state`, and `after_version` (in the same SQLite transaction as the domain mutation) to support **Scoped Reversible Undo** in MVP for `Create`, `Update`, `Archive / Unarchive`, `Add / Remove Dependency`, and batched agent proposals.
   - Undo requires `entity.version == log.after_version` (optimistic concurrency guard) to prevent silently overwriting newer changes. `Hard Delete` is explicitly **not undoable**.
8. **Identifiers, Preferences, Timestamps, and Enums**:
   - Primary keys use `UUIDv7` stored as 36-char `TEXT`.
   - `user_preferences` uses a Singleton Typed Table (`CHECK (id = 1)`).
   - All timestamps are UTC ISO-8601; calendar dates (`scheduled_date`, `due_date`, `target_date`) are pure `YYYY-MM-DD`.
   - Minimal MVP enums:
     - `goals` / `projects` / `milestones` status: `planned`, `active`, `paused`, `completed`, `cancelled`.
     - `tasks` status: `todo`, `in_progress`, `blocked` (manual external blockers only), `done`, `cancelled`.
     - `priority` (`projects`, `tasks`): `low`, `medium`, `high`, `urgent`.

## Consequences

- **Positive**: High data integrity in SQLite; zero Alembic conflict with LangGraph checkpointer; clean separation of concerns between `tasks`, `conversations.summary`, and `memories`; safe MVP Undo without full soft-delete leakage; Ollama-friendly IDs and minimal enums.
- **Negative / Trade-offs**: Application Services must maintain `version` increments and transactional log writes consistently across all mutations; `Hard Delete` requires clear UI confirmation because it cannot be undone; archiving a blocking task with dependency unlinking must snapshot removed edges for safe Undo.
- **Follow-up Actions**: Update `docs/database/erd.md` to reflect the confirmed 11-table schema and implement initial SQLAlchemy 2 models + Alembic migration in Phase 2.
