# Orbito — MVP Domain Model & Database Schema (ERD)

> **Document Status**: **Confirmed MVP Schema Baseline** (Phase 1 Sign-Off — see [ADR-0001](../architecture/decisions/0001-database-domain-schema-and-undo.md), amended by [ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md) for `user_preferences` LLM fields; Alembic migration `0002` implemented in Phase 4.5)  
> Core tables, relationships, deletion rules, and Undo invariants below are **Confirmed**. Secondary index tuning and post-MVP extensions remain explicitly separated below.

---

## 1. Confirmed Persistence Architecture

- **Two Local SQLite Files** (both stored under `ORBITO_DATA_DIR`, per [ADR-0003](../architecture/decisions/0003-tauri-fastapi-lifecycle-and-local-ipc.md)):
  1. **`orbito.db`**: Contains all **11 domain tables**, managed exclusively through **SQLAlchemy 2 + Alembic** with `PRAGMA foreign_keys = ON`.
  2. **`agent_checkpoints.db`**: Dedicated SQLite file managed by LangGraph's checkpointer for interrupt/resume execution state, loosely linked via `thread_id = conversation_id` (zero Alembic interference and zero direct agent writes to `orbito.db`).
- **Access Boundary**: All domain reads and writes flow through `Application Services → Persistence Layer → orbito.db`. The AI agent never accesses SQLite directly.
- **Identity Constraint (Option A)**: Local application data stays strictly separate from any future Cloud Identity database. **Never create foreign keys across separate databases.**
- **Identifier & Time Standards**:
  - Primary keys: **`UUIDv7`** stored as 36-char `TEXT` (except Singleton `user_preferences.id = 1`).
  - Timestamps (`created_at`, `updated_at`, `archived_at`, etc.): **UTC ISO-8601**.
  - Calendar dates (`scheduled_date`, `due_date`, `target_date`): pure **`YYYY-MM-DD`** (timezone-independent).

---

## 2. Confirmed MVP Entity-Relationship Diagram (`orbito.db`)

```mermaid
erDiagram
    GOALS |o--o{ PROJECTS : "goal_id (RESTRICT)"
    PROJECTS ||--o{ MILESTONES : "project_id (RESTRICT)"
    PROJECTS |o--o{ TASKS : "project_id (RESTRICT)"
    MILESTONES |o--o{ TASKS : "milestone_id + project_id Composite FK (RESTRICT)"
    TASKS ||--o{ TASK_DEPENDENCIES : "task_id (CASCADE)"
    TASKS ||--o{ TASK_DEPENDENCIES : "depends_on_task_id (CASCADE)"
    GOALS |o--o{ CONVERSATIONS : "goal_id Exclusive Arc (SET NULL)"
    PROJECTS |o--o{ CONVERSATIONS : "project_id Exclusive Arc (SET NULL)"
    CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : "conversation_id (CASCADE)"
    CONVERSATIONS |o--o{ MEMORIES : "source_conversation_id (SET NULL)"
    PROJECTS |o--o{ MEMORIES : "project_id (SET NULL)"
    CONVERSATIONS |o--o{ AGENT_ACTION_LOGS : "conversation_id (SET NULL)"

    GOALS {
        text id PK "UUIDv7"
        text title
        text description "nullable"
        text status "planned|active|paused|completed|cancelled"
        text target_date "YYYY-MM-DD, nullable"
        int version "optimistic lock >= 1"
        text archived_at "UTC ISO-8601, nullable"
        text created_at
        text updated_at
    }

    PROJECTS {
        text id PK "UUIDv7"
        text goal_id FK "nullable, RESTRICT"
        text title
        text description "nullable"
        text status "planned|active|paused|completed|cancelled"
        text priority "low|medium|high|urgent"
        int version "optimistic lock >= 1"
        text archived_at "UTC ISO-8601, nullable"
        text created_at
        text updated_at
    }

    MILESTONES {
        text id PK "UUIDv7, UNIQUE(id, project_id)"
        text project_id FK "NOT NULL, RESTRICT"
        text title
        text description "nullable"
        text status "planned|active|paused|completed|cancelled"
        text target_date "YYYY-MM-DD, nullable"
        int version "optimistic lock >= 1"
        text archived_at "UTC ISO-8601, nullable"
        text created_at
        text updated_at
    }

    TASKS {
        text id PK "UUIDv7"
        text project_id FK "nullable (NULL = standalone)"
        text milestone_id FK "nullable, Composite FK with project_id"
        text title
        text description "nullable"
        text status "todo|in_progress|blocked|done|cancelled"
        text priority "low|medium|high|urgent"
        text scheduled_date "YYYY-MM-DD, nullable"
        text due_date "YYYY-MM-DD, nullable"
        int version "optimistic lock >= 1"
        text archived_at "UTC ISO-8601, nullable"
        text created_at
        text updated_at
    }

    TASK_DEPENDENCIES {
        text task_id PK,FK "CASCADE"
        text depends_on_task_id PK,FK "CASCADE, CHECK != task_id"
        text created_at
    }

    USER_PREFERENCES {
        int id PK "CHECK (id = 1)"
        text llm_base_url "default Gemini v1beta (ADR-0005)"
        text llm_model "default gemini-3.5-flash-lite (ADR-0005)"
        text timezone
        text work_day_start "HH:MM"
        text work_day_end "HH:MM"
        text default_approval_mode "always_ask|auto_tier1"
        text updated_at
    }

    CONVERSATIONS {
        text id PK "UUIDv7"
        text goal_id FK "nullable, Exclusive Arc, SET NULL"
        text project_id FK "nullable, Exclusive Arc, SET NULL"
        text title
        text summary "nullable, cross-thread context"
        text summary_updated_at "nullable"
        text archived_at "nullable"
        text created_at
        text updated_at
    }

    CONVERSATION_MESSAGES {
        text id PK "UUIDv7"
        text conversation_id FK "NOT NULL, CASCADE"
        text role "user|assistant|system"
        text content
        text proposal_group_id "nullable"
        text created_at
    }

    MEMORIES {
        text id PK "UUIDv7"
        text project_id FK "nullable (NULL = global), SET NULL"
        text source_conversation_id FK "nullable, SET NULL"
        text content
        text memory_type "preference|constraint|fact|project_note"
        text status "pending_review|active|rejected"
        text archived_at "nullable"
        text created_at
        text updated_at
    }

    USER_ACTION_LOGS {
        text id PK "UUIDv7"
        text batch_id "nullable, groups atomic multi-step ops"
        text action_type "create|update|archive|unarchive|delete|add_dep|remove_dep|undo"
        text target_entity_type
        text target_entity_id
        text target_title "snapshot for readability after delete"
        int after_version "nullable, optimistic undo check"
        text before_state_json "nullable"
        text after_state_json "nullable"
        text undone_at "nullable"
        text undo_of_log_id "nullable"
        text created_at
    }

    AGENT_ACTION_LOGS {
        text id PK "UUIDv7"
        text conversation_id FK "nullable, SET NULL"
        text run_id "LangGraph run identifier"
        text proposal_group_id "groups batch proposal items"
        text tool_name
        text action_type
        text risk_level "tier0|tier1|tier2"
        text approval_status "proposed|awaiting_approval|approved|rejected|executed|failed"
        text target_entity_type
        text target_entity_id "nullable before create"
        text target_title "snapshot"
        int after_version "nullable"
        text request_payload_json
        text before_state_json "nullable"
        text after_state_json "nullable"
        text error_message "nullable"
        text decided_at "nullable"
        text executed_at "nullable"
        text undone_at "nullable"
        text undo_of_log_id "nullable"
        text created_at
    }
```

---

## 3. Confirmed Integrity Rules & Domain Invariants

1. **Flexible Hierarchy + Composite FK (`goals`, `projects`, `milestones`, `tasks`)**:
   - `projects.goal_id` is nullable (standalone projects allowed).
   - `tasks.project_id` and `tasks.milestone_id` are nullable. No `is_daily_task` boolean column exists: `project_id IS NULL` is the single source of truth for standalone/inbox tasks, while `scheduled_date` / `due_date` drive daily execution views.
   - `milestones` defines `UNIQUE(id, project_id)`. `tasks` enforces a SQLite Composite Foreign Key `(milestone_id, project_id) REFERENCES milestones(id, project_id) ON DELETE RESTRICT`, plus `CHECK (milestone_id IS NULL OR project_id IS NOT NULL)` so a task can never point to a milestone belonging to a different project.
2. **Archive-First & `ON DELETE RESTRICT` Lifecycle**:
   - `archived_at` is stored separately from `status` so unarchiving or undoing preserves the entity's prior status.
   - Deleting a `Goal`, `Project`, or `Milestone` that still has child records is blocked at both SQLite (`ON DELETE RESTRICT`) and Application Service levels.
   - Deleting a `Task` cascades its rows in `task_dependencies` (`ON DELETE CASCADE`).
3. **Strict Blocking DAG (`task_dependencies`)**:
   - Single Finish-to-Start relationship (`task_id` depends on `depends_on_task_id`), Composite PK `(task_id, depends_on_task_id)`, `CHECK (task_id != depends_on_task_id)`.
   - Cross-project and standalone dependencies are permitted.
   - Application Services enforce DAG acyclicity (BFS/DFS cycle detection) before committing any new edge.
   - `is_blocked_by_dependencies` is computed dynamically (never persisted). `tasks.status = 'blocked'` is reserved strictly for manual external blockers.
   - Archiving a task that blocks unfinished downstream tasks returns a warning listing affected tasks and only archives + removes those edges in a single transaction after explicit user confirmation.
4. **Conversations & Summaries (`conversations`, `conversation_messages`)**:
   - `conversations` enforces Exclusive Arc: `CHECK (NOT (goal_id IS NOT NULL AND project_id IS NOT NULL))`, with `ON DELETE SET NULL` on both FKs so deleting a Goal/Project never deletes chat history.
   - `conversations.summary` stores concise cross-thread context for agents; `tasks` remains the primary source of truth for actual schedule conflict checks.
5. **Human-in-the-Loop Memories (`memories`)**:
   - Agent-proposed memories are created with `status = 'pending_review'` and are excluded from active context retrieval until explicitly approved by the user (`status = 'active'`).
   - Retrieved in MVP via structured filters (`status = 'active'`, `archived_at IS NULL`, matching `project_id` or `project_id IS NULL`) combined with **SQLite FTS5** virtual tables (see [ADR-0004](../architecture/decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md)).
6. **Split Audit Logs & Scoped Reversible Undo (`user_action_logs`, `agent_action_logs`)**:
   - Every domain mutation increments `entity.version` and writes its audit row (`before_state_json`, `after_state_json`, `after_version`) within the **same SQLite transaction**.
   - One-click Undo is supported in MVP for both `user_action_logs` and `agent_action_logs` across `create`, `update`, `archive`, `unarchive`, `add_dep`, `remove_dep`, and batched agent proposals (`proposal_group_id`), provided `current.version == log.after_version`.
   - `Hard Delete` is **not undoable** (and is blocked for the AI agent in MVP per `D-Block`).
7. **User Preferences & Secret Separation (`user_preferences`, ADR-0005)**:
   - `user_preferences` stores only non-secret configuration (`llm_base_url`, `llm_model`, `timezone`, work hours, `default_approval_mode`).
   - The Google Gemini API key is **never stored in `orbito.db`**; it is managed exclusively in Windows Credential Manager via `keyring` (`SecretStoreProtocol`).

---

## 4. Proposed Details (To Finalize During Phase 2 Implementation)

- **SQLite Operational Pragmas**: Enable `PRAGMA foreign_keys = ON` on every connection and evaluate `PRAGMA journal_mode = WAL` + `busy_timeout` for smooth concurrent UI + SSE agent reads/writes.
- **Secondary Indexes & FTS5 Tables**: Index `tasks(project_id, archived_at, status)`, `tasks(scheduled_date)`, `tasks(due_date)`, `task_dependencies(depends_on_task_id)`, `memories(project_id, status, archived_at)`, `agent_action_logs(proposal_group_id, approval_status)`, plus SQLite FTS5 virtual tables for `memories` (and optionally `tasks`).

---

## 5. Future Considerations

- **Local Embedding / Vector Index**: Post-MVP upgrade for semantic memory retrieval behind the `memories` service interface (keeping FTS5 as fallback).
- **Optional Cloud Identity Link (Option A)**: If cloud identity is ever approved, store any external account identifier strictly as unlinked local metadata—never as a cross-database foreign key.
- **Additional Dependency Types**: Optional `dependency_type` column defaulting to `'finish_to_start'` via additive Alembic migration if soft dependencies are ever required.
