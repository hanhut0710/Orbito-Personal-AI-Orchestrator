# Orbito — Development Roadmap

> **Document Status**: **Phase 0–4 Complete — Ready for Phase 5**  
> Phases 0–4 are **Confirmed** and complete. Phase 5 below covers hardening, local Ollama model evaluation, and Windows desktop packaging per [ADR-0001](../architecture/decisions/0001-database-domain-schema-and-undo.md) through [ADR-0004](../architecture/decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md).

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

### Phase 3: Desktop Shell & Deterministic Workspace UI *(Confirmed — Complete)*
**Goal**: Deliver a usable local-first Windows desktop app (`apps/desktop`) before wiring the AI agent.
- Initialized React + TypeScript (strict) + Vite + Tailwind CSS v4 + Vitest + ESLint inside `apps/desktop`, plus GitHub Actions CI (`.github/workflows/ci.yml`).
- Implemented Tauri 2 desktop shell (`apps/desktop/src-tauri/`) with Dev Mode & Managed Mode startup contract (ephemeral port, 256-bit `ORBITO_AUTH_TOKEN`, `ORBITO_DATA_DIR`, `/api/v1/health` polling, IPC `get_backend_config`, Windows-safe graceful shutdown via `POST /internal/shutdown` + parent-PID watchdog in FastAPI).
- Built full deterministic workspace UI: Dashboard (Today + Quick Capture + Standalone Inbox + Blocked tabs), Hierarchy (`Goals → Projects → Milestones → Tasks` + progress bars), Task Editor + cross-project DAG Dependencies, Archive-Blocked confirmation modal, Memories Human-in-the-Loop review queue + FTS5 search, Audit & 1-Click Undo, and User Preferences.
- **Exit Criteria Met**: Verified on Windows with `cargo test` (3/3 passed), live Tauri 2 desktop launch (`npm run tauri:dev`), `vitest` (4/4 passed), `eslint`, `tsc --noEmit`, `vite build`, and full backend suite (23/23 `pytest`, `ruff`, `mypy`).

---

### Phase 4: AI Agent Foundation (LangGraph + Ollama) *(Confirmed — Complete)*
**Goal**: Introduce safe, inspectable AI orchestration strictly on top of Application Services.
- Implemented async Ollama HTTP adapter (`modules/agent/ollama_client.py`) with `/api/v1/agent/ollama/health` and graceful offline fallback.
- Wired `AsyncSqliteSaver` on isolated `agent_checkpoints.db` (`modules/agent/graph.py`) with LangGraph `interrupt(...)` / `Command(resume=...)` workflow (`retrieve_context → plan_and_propose → risk_and_approval_gate → execute_approved → finalize`).
- Implemented typed Agent Tools (`modules/agent/tools.py`) calling Application Services exclusively (no direct DB access, `D-Block` rejecting all `Hard Delete` tools, `tier1`/`tier2` classification, and mandatory `pending_review` for `propose_memory`).
- Implemented REST + SSE (`run_id`) endpoints (`modules/agent/runner.py`, `router.py`) and React `fetch()` + `ReadableStream` SSE client (`apps/desktop/src/api/client.ts`), `AgentView` (Conversations, Ollama status, Proposal Review Card `G-A` with per-item toggles & reload recovery, Cancel), and `Agent Action Logs` + Group Undo in `AuditUndoView`.
- **Exit Criteria Met**: Verified end-to-end with 27/27 backend `pytest`, `ruff`, strict `mypy` (50 files), and 6/6 frontend `vitest`, `eslint`, `tsc --noEmit`, and `vite build`.

---

### Phase 5: Hardening, Evaluation & Windows Packaging *(Next Active Phase — Proposed)*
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
