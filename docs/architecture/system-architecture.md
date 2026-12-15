# Orbito — System Architecture

> **Document Status**: **Confirmed Architecture Baseline** (backed by [ADR-0001](./decisions/0001-database-domain-schema-and-undo.md) through [ADR-0005](./decisions/0005-gemini-api-llm-runtime-and-credential-storage.md); Phase 4.5 ADR-0005 migration complete)  
> Confirmed architectural decisions are explicitly marked as **Confirmed**. Remaining details are separated into **Proposed**, **Unresolved**, and **Future**.

---

## 1. Confirmed Architectural Decisions

These decisions are locked unless superseded via a new approved ADR in [`docs/architecture/decisions/`](./decisions/README.md):

1. **Architecture Style**: **Modular Monolith** inside a **Hybrid Desktop** application.
2. **Local-First Dual-SQLite Storage ([ADR-0001](./decisions/0001-database-domain-schema-and-undo.md))**:
   - `orbito.db` stores all 11 domain tables managed exclusively via SQLAlchemy 2 + Alembic (`PRAGMA foreign_keys = ON`).
   - `agent_checkpoints.db` isolates LangGraph checkpointer runtime state (linked loosely via `thread_id = conversation_id`).
   - Both live under `ORBITO_DATA_DIR`. All manual workspace capabilities operate **100% offline**; no cross-device sync or cloud backup infrastructure in initial scope.
3. **Confirmed Technology Stack**:
   - **Desktop Runtime**: Tauri 2 (Windows prioritized as primary initial target OS)
   - **Frontend**: React + TypeScript
   - **Backend**: Python + FastAPI
   - **ORM & Migrations**: SQLAlchemy 2 + Alembic
   - **Local Database**: SQLite (+ FTS5 for MVP memory/context retrieval)
   - **Validation & Contracts**: Pydantic (OpenAPI as single source of truth for frontend types)
   - **Agent Orchestration**: LangGraph
   - **LLM Runtime (BYOK — [ADR-0005](./decisions/0005-gemini-api-llm-runtime-and-credential-storage.md))**: Google Gemini API over HTTPS via `httpx` (default `gemini-3.5-flash-lite`, native JSON mode)
   - **OS Secret Storage ([ADR-0005](./decisions/0005-gemini-api-llm-runtime-and-credential-storage.md))**: Windows Credential Manager via `keyring` (`SecretStoreProtocol`; API key never stored in SQLite)
4. **Identity Strategy — Option A (Local-First + Cloud Identity)**:
   - Cloud identity stays strictly decoupled from local application data; no cloud auth/DB dependencies in initial scope; no cross-database foreign keys.
5. **Strict Agent Data Access Boundary & Risk Policy ([ADR-0004](./decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md))**:
   - Mandatory path: `Agent → Tools → Application Services → Persistence Layer → orbito.db`.
   - 4-tier Risk Matrix: Tier 0 read-only auto; Tier 1 single additive writes default-ask with user preference opt-in (except `memories`, which always require Human-in-the-Loop approval); Tier 2 modifying/bulk/archive/dependency writes always require approval; Tier 3 `Hard Delete` blocked from Agent tools in MVP (`D-Block`).
6. **Monorepo & Backend Modular Monolith Layout ([ADR-0002](./decisions/0002-repository-and-modular-monolith-layout.md))**:
   - Top-level `apps/desktop` (React + TS + Vite + `src-tauri/`) and `apps/backend` (Python + FastAPI).
   - Backend organized by vertical domain modules (`planning`, `preferences`, `conversations`, `memories`, `audit`, `agent` + `shared`), communicating across modules strictly via `service.py`.
7. **Tauri 2 ↔ FastAPI Lifecycle & Local IPC Security ([ADR-0003](./decisions/0003-tauri-fastapi-lifecycle-and-local-ipc.md))**:
   - Dev Mode allows external `uvicorn --reload`; Managed/Production Mode spawns FastAPI on an ephemeral `127.0.0.1` port with a 256-bit `ORBITO_AUTH_TOKEN`, `ORBITO_DATA_DIR`, strict CORS, `/api/v1/health` readiness probe, and Windows-safe graceful shutdown (`POST /internal/shutdown` + parent-PID watchdog).
8. **Frontend ↔ Agent Transport Protocol ([ADR-0004](./decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md))**:
   - **REST API + Server-Sent Events (SSE)** with decoupled `run_id`, consumed via `fetch()` + `ReadableStream` with `ORBITO_AUTH_TOKEN` header; pending approvals persisted in SQLite.

---

## 2. High-Level System Context (Confirmed)

```mermaid
flowchart TB
    subgraph Desktop["Local Desktop Runtime (apps/desktop — Tauri 2 + React/TS)"]
        UI["React + TypeScript UI"]
        TauriHost["Tauri 2 Shell (Lifecycle, Ephemeral Port, Auth Token, IPC)"]
    end

    subgraph Backend["Local Backend Process (apps/backend — FastAPI Modular Monolith)"]
        Auth["Local Token Auth & CORS Middleware"]
        API["REST + SSE API Layer (FastAPI + Pydantic)"]
        subgraph AgentLayer["modules/agent"]
            LG["LangGraph Orchestrator"]
            Tools["Typed Agent Tools (No Hard Delete in MVP)"]
        end
        Services["Application Services (planning, preferences, conversations, memories, audit/undo)"]
        Repo["Persistence Layer (Repositories + SQLAlchemy 2 / Alembic)"]
    end

    OrbitoDB[("orbito.db (11 Domain Tables + FTS5)")]
    CheckpointDB[("agent_checkpoints.db (LangGraph State)")]
    CredMgr[("Windows Credential Manager (Gemini API Key)")]
    Gemini["Google Gemini API (BYOK HTTPS / JSON Mode)"]

    TauriHost -. "env: PORT, TOKEN, DATA_DIR / shutdown" .-> Backend
    TauriHost -- "IPC: get_backend_config()" --> UI
    UI -- "REST + fetch() SSE (Bearer Token)" --> Auth
    Auth --> API
    API --> Services
    Services -- "keyring (SecretStore)" --> CredMgr
    API -- "runs / events / decision / cancel" --> LG
    LG -- "HTTPS + x-goog-api-key" --> Gemini
    LG -. "thread_id = conversation_id" .-> CheckpointDB
    LG --> Tools
    Tools -- "validated calls only" --> Services
    Services --> Repo
    Repo --> OrbitoDB
```

### Component Responsibilities

| Component | Status | Primary Responsibility | Explicit Non-Responsibilities |
|---|---|---|---|
| **Tauri 2 Shell** | Confirmed | Windowing, OS AppData path (`ORBITO_DATA_DIR`), spawning/shutting down FastAPI on Windows, ephemeral port & 256-bit token generation, IPC bootstrap. | Business logic, direct SQLite writes, LLM orchestration. |
| **React + TypeScript Frontend** | Confirmed | Structured project execution workspace, Proposal Review Cards (Toggle Checklist), Undo triggers, Gemini API key setup UI (write/delete only, masked display), REST + `fetch()` SSE client. | Direct DB access, business rule enforcement, direct Gemini API calls, persisting raw API keys in browser storage. |
| **FastAPI API Layer** | Confirmed | Token auth middleware, Pydantic validation, REST CRUD + SSE streaming endpoints, OpenAPI schema generation. | Raw SQL, domain rule duplication, direct ORM mutation outside services. |
| **Application Services** | Confirmed | Domain use cases, DAG cycle detection, archive-dependency warnings, transactional `version` increment + `user_action_logs`/`agent_action_logs` writes, Scoped Reversible Undo, risk checks, credential store mediation (`SecretStoreProtocol`). | HTTP transport concerns, LLM prompt formatting. |
| **LangGraph Orchestrator** | Confirmed | Stateful multi-step workflows (intent → retrieval → proposal → interrupt/approval → resume/execute → summary), persisted in `agent_checkpoints.db`. | Direct access to `orbito.db`, bypassing Application Services. |
| **Agent Tools** | Confirmed | Narrow, typed Pydantic wrappers calling Application Services only; no `Hard Delete` tool in MVP. | Business logic, direct SQLAlchemy/SQLite usage. |
| **Persistence Layer** | Confirmed | Module repositories using SQLAlchemy 2 + Alembic migrations over `orbito.db` (+ FTS5). | User-facing validation rules, LLM logic, storing API keys, HTTP status codes. |
| **Google Gemini API (BYOK)** | Confirmed *(ADR-0005)* | Cloud LLM inference over HTTPS (`responseMimeType: "application/json"`) using user's API key stored in Windows Credential Manager. | State persistence, business authority, credential storage. |

---

## 3. AI Agent Execution & Approval Flow (Confirmed Protocol, Proposed Endpoint Shapes)

```mermaid
sequenceDiagram
    actor User
    participant UI as React UI
    participant API as FastAPI (REST + SSE)
    participant LG as LangGraph Agent
    participant Tools as Agent Tools
    participant Svc as Application Services
    participant DB as orbito.db
    participant CP as agent_checkpoints.db

    User->>UI: Submit prompt in Conversation
    UI->>API: POST /api/v1/conversations/{id}/runs (Bearer Token)
    API-->>UI: 202 Accepted { run_id }
    UI->>API: GET /api/v1/agent/runs/{run_id}/events (fetch SSE)
    API->>LG: Start graph run (thread_id = conversation_id)
    LG->>Tools: Tier 0 read-only tools (tasks, summaries, FTS5 active memories)
    Tools->>Svc: Query domain services
    Svc->>DB: Read via repositories
    DB-->>Svc: Validated data
    Svc-->>Tools: DTOs
    Tools-->>LG: Structured context
    LG->>Svc: Record proposed actions (proposal_group_id)
    Svc->>DB: Insert agent_action_logs (status: awaiting_approval)
    LG->>CP: Persist interrupt checkpoint
    LG-->>API: Emit SSE event: approval_required
    API-->>UI: Render Proposal Review Card (Toggle Checklist)
    User->>UI: Approve All / Toggle Items / Reject
    UI->>API: POST /api/v1/agent/runs/{run_id}/decision
    API->>LG: Resume from checkpoint with selected item IDs
    alt Approved (full or subset)
        LG->>Tools: Execute approved tools
        Tools->>Svc: Validate, increment version, mutate & log in 1 transaction
        Svc->>DB: Commit domain change + update agent_action_logs (executed)
        DB-->>Svc: Committed state
        Svc-->>Tools: Result DTO
        Tools-->>LG: Execution result
    else Rejected
        LG->>Svc: Update agent_action_logs (rejected)
    end
    LG-->>API: Emit SSE event: run_completed
    API-->>UI: Refresh workspace views & conversation messages
```

---

## 4. Confirmed Repository & Modular Monolith Structure ([ADR-0002](./decisions/0002-repository-and-modular-monolith-layout.md))

```text
apps/
├── desktop/                     # React + TypeScript + Vite + src-tauri/ (Tauri 2)
└── backend/
    ├── alembic/                 # Migrations targeting orbito.db exclusively
    ├── tests/
    └── src/orbito/
        ├── modules/
        │   ├── planning/        # goals, projects, milestones, tasks, task_dependencies
        │   ├── preferences/     # singleton user_preferences
        │   ├── conversations/   # conversations, conversation_messages, summaries
        │   ├── memories/        # human-in-the-loop memories + SQLite FTS5 retrieval
        │   ├── audit/           # user_action_logs, agent_action_logs, Scoped Undo engine
        │   └── agent/           # LangGraph graphs, nodes, tools, Gemini LLM adapter, SSE runner
        └── shared/              # DB engine/session, Base ORM, UUIDv7, UTC clock, errors, auth, secrets (keyring)
```

Cross-module rule (**Confirmed**): Modules interact strictly via public Application Services (`service.py`), never by importing another module's `repository.py` directly.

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

## 6. Security, Privacy & Reliability Baseline (Confirmed Core, Proposed Tuning)

- **Loopback + Ephemeral Token (Confirmed)**: Bind strictly to `127.0.0.1`, enforce 256-bit `ORBITO_AUTH_TOKEN` on all REST/SSE/shutdown routes in Managed Mode, and restrict CORS to Tauri WebView origins.
- **SQLite Integrity (Confirmed / Proposed)**: `PRAGMA foreign_keys = ON` is mandatory; evaluate `PRAGMA journal_mode = WAL` + `busy_timeout` during Phase 2.
- **LLM Untrusted Output Posture (Confirmed)**: Validate every Gemini API tool call and structured payload with Pydantic and Application Service invariants; enforce bounded LangGraph step limits and HTTP request timeouts; handle `401/403`, `429` rate limits, and network offline failures cleanly without impacting manual workspace usage.
- **Credential Hygiene & Privacy Disclosure (Confirmed — ADR-0005)**: Store the Gemini API key exclusively in Windows Credential Manager (`keyring`); transmit it only via the `x-goog-api-key` header; never persist it in `orbito.db`, logs, or raw REST responses; disclose clearly in UI that running the Agent sends relevant context to Google Gemini API.
- **Graceful Cancellation (Confirmed)**: Support `POST /api/v1/agent/runs/{run_id}/cancel` to abort in-flight Gemini/LangGraph runs cleanly.

---

## 7. Remaining Minor Unresolved Details (Non-Blocking)

All major architectural decisions are confirmed in ADR-0001 through ADR-0005. Remaining Phase 5 operational item:

1. **Phase 5 Distribution Packaging Tool**: Choose between bundled standalone Python runtime (`python-build-standalone`) vs. PyInstaller `onedir` sidecar when entering Phase 5 Windows packaging.

---

## 8. Future Considerations

- Semantic memory retrieval (embedding models + vector search behind the `memories` service interface, upgrading from MVP SQLite FTS5).
- Optional multi-provider LLM support (e.g. re-introducing local Ollama or other OpenAI-compatible providers behind `LLMClientProtocol` if needed later).
- Cloud Identity integration (Option A) with optional account sign-in.
- Encrypted local database for sensitive workspace data at rest.
- Export/import pipelines and optional user-configured backup targets.
- Cross-device synchronization architecture (requires dedicated conflict-resolution ADR).
- Pluggable external tools governed by the same risk and approval framework.
