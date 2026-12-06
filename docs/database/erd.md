# Orbito — Initial Domain Model & Conceptual ERD

> **Important Status Notice**: This document defines the **initial conceptual domain model** for Orbito—**not** a finalized SQLite database schema.  
> Do not generate SQLAlchemy models or Alembic migrations from this document until the **Unresolved Questions** in Section 4 are explicitly reviewed and confirmed.

---

## 1. Confirmed Persistence Decisions

- **Primary Database**: Local **SQLite**.
- **ORM & Migrations**: **SQLAlchemy 2** and **Alembic**.
- **Access Rule**: All database reads and writes must flow through Application Services and the Persistence Layer. The AI agent never queries or mutates SQLite directly.
- **Identity Constraint (Option A)**: Local application data stays independent of any future Cloud Identity database. **Never create foreign keys across separate databases.**
- **Confirmed Initial Domain Entities**:
  1. `Goals`
  2. `Projects`
  3. `Milestones`
  4. `Tasks`
  5. `Task Dependencies`
  6. `User Preferences`
  7. `Conversations`
  8. `Memories`
  9. `Action Logs`
- **Confirmed Primary Hierarchy**: `Goals → Projects → Milestones → Tasks`.

---

## 2. Initial Conceptual Entity-Relationship Diagram

> *Solid relationships in the primary hierarchy reflect the confirmed core structure; optionality (`|o` vs `||`), supporting links, and exact columns remain **Proposed / Unresolved** pending schema sign-off.*

```mermaid
erDiagram
    GOALS ||--o{ PROJECTS : "aligns_with (cardinality unresolved)"
    PROJECTS ||--o{ MILESTONES : "contains (optionality unresolved)"
    MILESTONES ||--o{ TASKS : "groups (optionality unresolved)"
    TASKS ||--o{ TASK_DEPENDENCIES : "task_id"
    TASKS ||--o{ TASK_DEPENDENCIES : "depends_on_task_id"
    CONVERSATIONS ||--o{ ACTION_LOGS : "may_trigger (proposed)"
    CONVERSATIONS ||--o{ MEMORIES : "may_derive (proposed)"

    GOALS {
        string id PK "format unresolved (UUID vs int)"
        string title
        string description
        string status "enum unresolved"
    }

    PROJECTS {
        string id PK
        string goal_id FK "nullable? unresolved"
        string title
        string description
        string status "enum unresolved"
    }

    MILESTONES {
        string id PK
        string project_id FK
        string title
        string target_date "proposed"
        string status "enum unresolved"
    }

    TASKS {
        string id PK
        string milestone_id FK "nullable? unresolved"
        string project_id FK "direct link? unresolved"
        string title
        string status "enum unresolved"
        string due_date "proposed"
    }

    TASK_DEPENDENCIES {
        string id PK "or composite PK (unresolved)"
        string task_id FK
        string depends_on_task_id FK
        string dependency_type "proposed"
    }

    USER_PREFERENCES {
        string id PK "singleton vs key-value (unresolved)"
        string preference_key "proposed"
        string preference_value "proposed"
    }

    CONVERSATIONS {
        string id PK
        string title "proposed"
        string context_scope "unresolved"
    }

    MEMORIES {
        string id PK
        string content
        string memory_type "proposed"
        string source_conversation_id FK "nullable, proposed"
    }

    ACTION_LOGS {
        string id PK
        string actor_type "user vs agent (proposed)"
        string action_type "proposed"
        string risk_level "proposed"
        string approval_status "proposed"
        string payload_json "proposed"
        string conversation_id FK "nullable, proposed"
    }
```

---

## 3. Initial Entity Responsibilities (Confirmed Concepts, Proposed Attributes)

| Entity | Role in Domain | Proposed Key Attributes (Not Final) |
|---|---|---|
| **Goals** | Long-horizon personal objectives that anchor projects. | `id`, `title`, `description`, `status`, `target_date`, timestamps |
| **Projects** | Concrete initiatives pursuing a goal (or standalone if allowed). | `id`, `goal_id`, `title`, `description`, `status`, `priority`, timestamps |
| **Milestones** | Time- or outcome-bound checkpoints inside a project. | `id`, `project_id`, `title`, `description`, `target_date`, `status`, timestamps |
| **Tasks** | Actionable work items executed day-to-day. | `id`, `project_id`, `milestone_id`, `title`, `description`, `status`, `priority`, `due_date`, timestamps |
| **Task Dependencies** | Directed blocking/prerequisite links between tasks. | `task_id`, `depends_on_task_id`, optional `dependency_type`, `created_at` |
| **User Preferences** | Local user settings (e.g., Ollama model, UI preferences, approval defaults). | Single-row typed settings table or typed key/value store |
| **Conversations** | Persistent user-agent dialogue sessions. | `id`, `title`, linked context metadata, timestamps (plus separate `Conversation Messages` table — see Unresolved #3) |
| **Memories** | Curated, persistent facts/context about the user's preferences, constraints, or project knowledge. | `id`, `content`, `category/scope`, provenance link, active/archived flag, timestamps |
| **Action Logs** | Immutable audit log of proposed, approved, rejected, executed, and failed actions. | `id`, `actor`, `tool/service_name`, `target_entity`, `risk_level`, `status`, `request/result_payload`, `conversation_id`, timestamps |

---

## 4. Unresolved Schema Questions & Explicit Assumptions

Do **not** silently decide the following items; resolve them with human approval before writing SQLAlchemy models or the first Alembic migration:

1. **Hierarchy Strictness (Optional Parents)**:
   - Can a `Project` exist without a `Goal` (`goal_id` nullable)?
   - Can a `Task` belong directly to a `Project` without a `Milestone` (`milestone_id` nullable)?
   - Can a quick daily/inbox `Task` exist without either a `Project` or `Milestone`?
2. **Task-to-Project Relationship**:
   - If `milestone_id` is nullable, should `Tasks` carry a direct `project_id` FK in addition to `milestone_id` (requiring an invariant check that `task.project_id == milestone.project_id`)?
3. **Conversation Messages Storage**:
   - The initial domain list includes `Conversations`, but storing multi-turn messages cleanly will likely require a child `Conversation Messages` entity (and/or LangGraph checkpointer state). Confirm whether `Conversation Messages` should be modeled explicitly in the domain schema.
4. **Memory Scoping & Provenance**:
   - Should `Memories` be global to the user, optionally scoped to a `Goal` or `Project`, or tagged with free-form labels?
   - Should memories include explicit confidence/verification flags or soft-delete/archive states?
5. **Action Log Scope & Granularity**:
   - Should `Action Logs` record **only** AI agent proposals/executions, or **all** user + agent domain mutations?
   - Should `Action Logs` store before/after snapshots to support future undo, or only structured intent + outcome payloads?
6. **Task Dependencies Semantics**:
   - Are dependencies strictly `blocks` / `depends_on` (DAG enforced by Application Services to prevent cycles), or are multiple dependency types needed?
   - What happens to dependencies when a referenced task is archived or deleted?
7. **Primary Keys & Timestamps**:
   - Use UUIDv7/UUIDv4 strings vs. auto-incrementing integer primary keys?
   - Standardize all timestamps in UTC ISO-8601?
8. **Deletion Strategy**:
   - Hard delete with cascading rules vs. soft delete (`archived_at` / `deleted_at`) for Goals, Projects, Milestones, Tasks, and Memories?
9. **User Preferences Structure**:
   - Typed single-row settings table (safer migrations, Pydantic alignment) vs. extensible key-value table?

---

## 5. Future Considerations

- **SQLite Full-Text Search (FTS5)** virtual tables for fast local search across Tasks, Conversations, and Memories.
- **Local Vector Indexing** (e.g., via SQLite extensions or separate local index) if keyword/structured retrieval proves insufficient for `Memories`.
- **Optional Cloud Identity Link (Option A)**: If cloud identity is introduced later, store any external account reference strictly as an unlinked local metadata string—never as a cross-database foreign key.
- **Database Integrity & Performance Tuning**: `PRAGMA foreign_keys = ON`, WAL mode, and targeted secondary indexes once real query patterns are known.
