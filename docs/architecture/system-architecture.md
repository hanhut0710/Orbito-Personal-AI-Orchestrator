# Orbito — System Architecture

> **Document Status**: Architectural Foundation  
> Confirmed architectural decisions are explicitly marked as **Confirmed**. Structural details not yet approved are marked as **Proposed**, **Unresolved**, or **Future**.

---

## 1. Confirmed Architectural Decisions

These decisions are locked unless explicitly revised through an approved ADR in [`docs/architecture/decisions/`](./decisions/README.md):

1. **Architecture Style**: **Modular Monolith** inside a **Hybrid Desktop** application.
2. **Local-First Primary Storage**: SQLite is the sole primary database for local application data. Core product capabilities must not depend on cloud services. No cross-device sync or backup infrastructure in initial scope.
3. **Confirmed Technology Stack**:
   - **Desktop Runtime**: Tauri 2
   - **Frontend**: React + TypeScript
   - **Backend**: Python + FastAPI
   - **ORM & Migrations**: SQLAlchemy 2 + Alembic
   - **Local Database**: SQLite
   - **Validation & Contracts**: Pydantic
   - **Agent Orchestration**: LangGraph
   - **Local LLM Runtime**: Ollama
4. **Identity Strategy — Option A (Local-First + Cloud Identity)**:
   - Cloud identity is strictly decoupled from local application data.
   - No cloud identity infrastructure or cloud database dependency in the initial implementation.
   - No foreign keys across separate databases.
5. **Strict Agent Data Access Boundary**:
   - The AI agent must never manipulate SQLite directly.
   - Mandatory path: `Agent → Tools → Application Services → Persistence Layer → SQLite`.
   - All agent actions require explicit validation, authorization/policy checks, risk assessment, and user approval where appropriate.

---

## 2. High-Level System Context (Confirmed Boundaries, Proposed Details)

```mermaid
flowchart TB
    subgraph Desktop["Local Desktop Runtime (Tauri 2)"]
        UI["React + TypeScript UI"]
        TauriHost["Tauri 2 Shell & Process Lifecycle"]
    end

    subgraph Backend["Local Backend Process (Python + FastAPI Modular Monolith)"]
        API["REST API Layer (FastAPI + Pydantic)"]
        subgraph AgentLayer["AI Agent Subsystem"]
            LG["LangGraph Orchestrator"]
            Tools["Typed Agent Tools"]
        end
        Services["Application Services (Business Logic, Policy, Risk, Transactions)"]
        Repo["Persistence Layer (Repositories + SQLAlchemy 2 / Alembic)"]
    end

    SQLite[("Local SQLite Database")]
    Ollama["Local LLM Runtime (Ollama)"]

    TauriHost -. "manages lifecycle" .-> Backend
    UI -- "REST API (JSON / HTTP)" --> API
    API --> Services
    API -- "agent session & approval endpoints" --> LG
    LG -- "LLM inference" --> Ollama
    LG --> Tools
    Tools -- "validated calls only" --> Services
    Services --> Repo
    Repo --> SQLite
```

### Component Responsibilities

| Component | Status | Primary Responsibility | Explicit Non-Responsibilities |
|---|---|---|---|
| **Tauri 2 Shell** | Confirmed | Desktop windowing, OS integration, launching/supervising the local FastAPI backend, secure local config paths. | Business logic, direct SQLite writes, LLM orchestration. |
| **React + TypeScript Frontend** | Confirmed | Structured project management UI, agent chat/proposal review UI, client-side state, REST API consumption. | Direct DB access, business rule enforcement, direct Ollama calls. |
| **FastAPI REST Layer** | Confirmed | HTTP routing, Pydantic request/response validation, error mapping, streaming/polling for agent runs. | Raw SQL, domain rule duplication, direct ORM mutation outside services. |
| **Application Services** | Confirmed | Domain use cases, invariant enforcement (e.g., dependency cycle checks), transaction boundaries, risk evaluation, Action Log recording. | HTTP transport concerns, LLM prompt formatting. |
| **LangGraph Orchestrator** | Confirmed | Multi-step agent workflow state machine (intent → retrieval → planning → proposal → interrupt for approval → execution). | Direct database access, bypassing Application Services. |
| **Agent Tools** | Confirmed | Thin typed wrappers exposing safe read/write capabilities backed strictly by Application Services. | Business logic, direct SQLAlchemy/SQLite usage. |
| **Persistence Layer** | Confirmed | Repository/DAO abstractions built on SQLAlchemy 2 + Alembic migrations over SQLite. | User-facing validation rules, LLM logic, HTTP status codes. |
| **Ollama** | Confirmed | Local LLM model hosting and inference over local HTTP API. | State persistence, business authority. |

---

## 3. AI Agent Execution & Approval Flow (Proposed Design)

```mermaid
sequenceDiagram
    actor User
    participant UI as React UI
    participant API as FastAPI REST API
    participant LG as LangGraph Agent
    participant Tools as Agent Tools
    participant Svc as Application Services
    participant DB as Persistence / SQLite

    User->>UI: Submit request (e.g., plan project milestone)
    UI->>API: POST /api/v1/agent/runs
    API->>LG: Start graph run with conversation context
    LG->>Tools: Read-only context tools (goals, projects, tasks, memories)
    Tools->>Svc: Query domain services
    Svc->>DB: Read via repositories
    DB-->>Svc: Context data
    Svc-->>Tools: Validated DTOs
    Tools-->>LG: Structured context
    LG->>Svc: Evaluate proposed action(s) + risk level
    Svc->>DB: Write Action Log (status: proposed / awaiting_approval)
    LG-->>API: Interrupt with structured Action Proposal(s)
    API-->>UI: Render Proposal Review Card
    User->>UI: Approve or Reject proposal
    UI->>API: POST /api/v1/agent/runs/{id}/decision
    API->>LG: Resume graph with user decision
    alt Approved
        LG->>Tools: Execute approved tool(s)
        Tools->>Svc: Validate & run domain mutation
        Svc->>DB: Commit domain change + Action Log (executed)
        DB-->>Svc: Committed state
        Svc-->>Tools: Result DTO
        Tools-->>LG: Execution result
    else Rejected
        LG->>Svc: Record Action Log (rejected)
    end
    LG-->>API: Final response + updated state summary
    API-->>UI: Refresh workspace views & conversation
```

> **Note**: Endpoint paths (e.g., `/api/v1/agent/runs`) and exact interrupt/resume mechanics are **Proposed** and will be refined when designing the API contract and LangGraph state schema.

---

## 4. Proposed Modular Monolith Boundaries

To keep the FastAPI backend maintainable without premature microservices, the following internal domain modules are **Proposed**:

- `planning` — Goals, Projects, Milestones, Tasks, Task Dependencies.
- `preferences` — User Preferences and local runtime settings (e.g., Ollama model selection).
- `conversations` — Conversation threads and message history.
- `memory` — Curated user/project memories and retrieval helpers.
- `audit` — Action Logs (proposals, approvals, executions, failures).
- `agent` — LangGraph graph definitions, prompts, Ollama adapter, and typed tool adapters.
- `shared` — Cross-cutting primitives (DB engine/session factory, base errors, clock/ID helpers).

Cross-module rule (Proposed): Modules communicate through their public service interfaces, not by importing another module's SQLAlchemy models or repositories directly.

---

## 5. Identity Boundary: Option A (Confirmed Direction)

**Selected Direction**: **Option A — Local-First + Cloud Identity**

- Local SQLite stores all user work data and operates fully offline.
- Future Cloud Identity (if and when approved) will live in an independent identity layer/service outside the local domain schema.
- **Hard Rules**:
  - Do **not** implement cloud auth or add cloud database dependencies in the initial implementation.
  - Do **not** define foreign-key constraints spanning local SQLite and any external identity database.
  - If a local profile/workspace identifier is ever needed later to associate local data with a cloud account, store it as an opaque, nullable local metadata attribute—never as a cross-database foreign key.

---

## 6. Security, Privacy & Reliability Considerations (Proposed Baseline)

- **Localhost Binding**: Bind the local FastAPI server exclusively to loopback (`127.0.0.1`), never `0.0.0.0`.
- **Local IPC Authentication (Unresolved)**: Consider a per-session ephemeral token shared between Tauri and FastAPI so arbitrary local processes cannot invoke destructive endpoints.
- **SQLite Integrity**: Enable `PRAGMA foreign_keys = ON` and evaluate WAL mode (`PRAGMA journal_mode = WAL`) for safe concurrent reads/writes from UI + agent runs.
- **LLM Untrusted Output Posture**: Treat every tool call and JSON payload produced by Ollama as untrusted input subject to strict Pydantic validation and Application Service policy checks.
- **Bounded Execution**: Enforce strict recursion/step limits and timeouts on LangGraph runs and Ollama calls.

---

## 7. Unresolved Architectural Questions

The following architectural decisions require human review and approval before implementation:

1. **FastAPI Packaging & Lifecycle under Tauri 2**: How will Tauri spawn and manage the Python FastAPI backend in dev vs. packaged desktop builds (e.g., local venv during dev, PyInstaller/Nuitka sidecar vs. bundled Python runtime for distribution)?
2. **Backend Port & Local Auth**: Should FastAPI use a fixed local port in dev and an ephemeral free port + per-launch bearer token in production?
3. **Streaming vs. Polling for Agent Runs**: Should frontend-to-backend agent progress and approval interrupts use Server-Sent Events (SSE), WebSockets, or HTTP polling?
4. **LangGraph Checkpointer Storage**: Should LangGraph store workflow checkpoints in the same SQLite database (in dedicated checkpointer tables) or a separate local SQLite file to keep domain migrations isolated?
5. **Repository Layout**: Should the codebase use a top-level split like `apps/desktop` (Tauri + React) and `apps/backend` (FastAPI), or `frontend/`, `src-tauri/`, and `backend/`?
6. **Memory Retrieval Strategy**: Should initial memory retrieval use structured metadata + SQLite FTS5, or introduce local embeddings via Ollama?

---

## 8. Future Considerations

- Cloud Identity integration (Option A) with optional account sign-in.
- Encrypted local database or OS keychain integration for sensitive tokens.
- Export/import pipelines and optional user-configured backup targets.
- Cross-device synchronization architecture (would require dedicated conflict-resolution ADR).
- Pluggable external tools (MCP or local integrations) governed by the same risk and approval framework.
