# Orbito — Development Roadmap

> **Document Status**: **Phase 0, Phase 1 & Phase 2 Complete — Ready for Phase 3**  
> Phase 0, Phase 1, and Phase 2 are **Confirmed** and complete. Phases 3–5 below reflect the confirmed architectural decisions from [ADR-0001](../architecture/decisions/0001-database-domain-schema-and-undo.md) through [ADR-0004](../architecture/decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md).

---

## 1. Guiding Delivery Principles (Confirmed)

- **Foundation Before Code**: Establish clear architecture, rules, domain contracts, and approval gates before scaffolding frameworks.
- **Product Before Chatbot**: Build a dependable local-first project execution core first; layer AI orchestration cleanly on top of real Application Services.
- **Verify Every Phase**: Each phase must end with concrete, verifiable exit criteria (tests, migrations, contract checks, or end-to-end validation).
- **Windows-First Initial Verification**: Prioritize Windows as the first development and verification OS while keeping contracts OS-clean.
- **Respect Initial Scope**: Do not pull cloud identity, multi-device sync, or backup infrastructure into early phases without explicit approval.

---

## 2. Delivery Phases

### Phase 0: AI Engineering Foundation *(Confirmed — Complete)*
- Root `AGENTS.md`, modular `.agents/rules/*.md`, and foundational documentation under `docs/`.
- **Exit Criteria Met**: All foundation files validated; zero premature source code or dependencies introduced.

---

### Phase 1: Design Alignment & Schema Sign-Off *(Confirmed — Complete)*
- Completed interactive architecture & domain design review covering all 10 major design decisions.
- Recorded and confirmed:
  - [ADR-0001](../architecture/decisions/0001-database-domain-schema-and-undo.md) — 11-table `orbito.db` schema, separate `agent_checkpoints.db`, Composite FK, Archive-first + `ON DELETE RESTRICT`, DAG `task_dependencies`, `conversation_messages` + `summary`, Human-in-the-loop `memories`, split `user_action_logs` / `agent_action_logs`, Scoped Reversible Undo, `UUIDv7`, and Singleton `user_preferences`.
  - [ADR-0002](../architecture/decisions/0002-repository-and-modular-monolith-layout.md) — `apps/desktop` + `apps/backend` monorepo and Package-by-Module backend structure.
  - [ADR-0003](../architecture/decisions/0003-tauri-fastapi-lifecycle-and-local-ipc.md) — Dev vs. Managed Tauri ↔ FastAPI lifecycle, ephemeral port + 256-bit `ORBITO_AUTH_TOKEN`, `ORBITO_DATA_DIR`, Windows-first graceful shutdown, Phase 5 packaging deferral.
  - [ADR-0004](../architecture/decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md) — REST + SSE (`run_id`, `fetch()` streaming), 4-tier Risk Matrix (`D-Block` on Hard Delete), Toggle Checklist batch approval (`G-A`), and Structured Filter + SQLite FTS5 memory retrieval (`M-FTS`).
- **Exit Criteria Met**: Human sign-off obtained on finalized MVP ERD, architectural boundaries, and agent safety policies.

---

### Phase 2: Backend Core & Persistence Layer *(Confirmed — Complete)*
**Goal**: Build the deterministic Python + FastAPI modular monolith (`apps/backend`) and `orbito.db` persistence layer—without LangGraph/Ollama complexity yet.
- Initialized `apps/backend` (`uv`, FastAPI, SQLAlchemy 2, Alembic, Pydantic) with `ORBITO_DATA_DIR`, `ORBITO_AUTH_TOKEN` middleware, `/api/v1/health`, and authenticated `/internal/shutdown`.
- Implemented Alembic initial migration (`0001_initial_schema`) covering all 11 confirmed domain tables, Composite FK, `ON DELETE RESTRICT`/`CASCADE`/`SET NULL`, SQLite FTS5 virtual table + sync triggers for `memories`, `PRAGMA foreign_keys = ON`, and WAL mode.
- Implemented Package-by-Module repositories, Application Services, and REST APIs for `preferences`, `planning` (DAG cycle detection + archive-blocking confirmation + progress rollups), `conversations` (Exclusive Arc + messages + cross-thread `summary`), `memories` (Human-in-the-loop `pending_review → active/rejected` + FTS5 search), and `audit` (split `user_action_logs` / `agent_action_logs` + Scoped Reversible Undo for single actions, user batches, and agent proposal groups).
- **Exit Criteria Met**: Clean Alembic upgrade/downgrade cycle, 23/23 passing `pytest` integration & integrity tests, clean `ruff` and strict `mypy` checks, and verified OpenAPI 3.x contract.

---

### Phase 3: Desktop Shell & Deterministic Workspace UI *(Next Active Phase — Proposed)*
**Goal**: Deliver a usable local-first Windows desktop app (`apps/desktop`) before wiring the AI agent.
- Initialize Tauri 2 + React + TypeScript inside `apps/desktop`.
- Implement Tauri Dev Mode & Managed Mode startup contract (ephemeral port, 256-bit token, `/api/v1/health` polling, IPC `get_backend_config()`, Windows graceful shutdown + parent-PID watchdog).
- Build core workspace views for `Goals → Projects → Milestones → Tasks`, Standalone/Inbox & Today (`scheduled_date`/`due_date`) views, `Task Dependencies`, `User Preferences`, and `user_action_logs` Undo controls.
- **Exit Criteria**: User can launch Orbito locally on Windows, manage the full hierarchy and dependencies offline, trigger Scoped Reversible Undo, and persist data reliably in `orbito.db`.

---

### Phase 4: AI Agent Foundation (LangGraph + Ollama) *(Proposed)*
**Goal**: Introduce safe, inspectable AI orchestration strictly on top of Application Services.
- Integrate Ollama health checks, model configuration via `user_preferences`, and graceful offline fallback.
- Wire `agent_checkpoints.db` for LangGraph interrupt/resume state (`thread_id = conversation_id`).
- Build narrow typed Agent Tools (Tier 0 read-only + Tier 1/Tier 2 proposal tools; no `Hard Delete` tool per `D-Block`) calling Application Services exclusively.
- Implement LangGraph workflow: intent understanding → context retrieval (`tasks`, `conversations.summary`, FTS5 active `memories`) → action/memory proposal → risk gate & interrupt → resume & execute → update `conversations.summary`.
- Implement REST + SSE (`run_id`) endpoints and React `fetch()` SSE client with Cancel support, Proposal Review Cards (Approve All / Reject All / Toggle Checklist `G-A`), Memory Review queue (`pending_review`), and `agent_action_logs` Undo UI.
- **Exit Criteria**: End-to-end verified flow where the agent retrieves real project context, streams progress via SSE, pauses for user approval (surviving UI reload), executes approved items through services, supports Undo, and rejects/cancels cleanly.

---

### Phase 5: Hardening, Evaluation & Windows Packaging *(Proposed)*
**Goal**: Make Orbito dependable and distributable for daily personal execution.
- Prompt and tool-calling reliability evaluation across target local Ollama models.
- Edge-case verification (Ollama offline, malformed tool calls, concurrent UI + agent edits triggering Undo version conflict, Windows shutdown/zombie-process checks).
- Package FastAPI backend for Windows desktop distribution (bundled standalone Python runtime or PyInstaller `onedir` sidecar) and validate full Tauri 2 installer.
- **Exit Criteria**: Passing automated test suite, verified offline resilience, and clean Windows desktop build.

---

## 3. Remaining Minor Sequencing Questions (Before Scaffolding Phase 2)

1. **Vertical Slice vs. Backend-First**: Confirm whether to build all Phase 2 backend modules (`planning`, `preferences`, `conversations`, `memories`, `audit/undo`) before starting Phase 3 UI, or deliver a thin vertical slice first.
2. **Test & Lint Tooling**: Confirm preferred Python (`pytest` + `ruff` + `mypy`/`pyright`) and TypeScript (`vitest` + `eslint`) tools before initializing `apps/backend` and `apps/desktop`.

---

## 4. Future Roadmap Horizon (Out of Initial Scope)

- **Post-MVP Semantic Memory Retrieval**: Upgrade `memories` retrieval from SQLite FTS5 to local Ollama embedding models + vector search.
- **Inline Proposal Card Editing**: Allow editing individual fields inside Proposal Cards before execution.
- **Option A Cloud Identity**: Optional cloud sign-in kept completely separate from local SQLite tables.
- **Local Export / Backup & Sync**: User-triggered export/import, optional backup strategies, or cross-device sync via future ADRs.
- **Extended Agent Capabilities**: Additional local tools and optional external integrations governed by the same risk framework.
