# Orbito — Development Roadmap

> **Document Status**: **Phase 0–4.5 Complete — Phase 5 (Hardening, Gemini Evaluation & Windows Packaging) Next**  
> Phases 0–4.5 are **Confirmed** and complete. Following pre-Phase 5 hardware testing on RTX/GTX 2050 (4GB VRAM), [ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md) has been **Confirmed** and implemented in Phase 4.5, migrating the LLM runtime to Google Gemini API (BYOK) with Windows Credential Manager storage (`keyring`) ahead of Phase 5 evaluation, hardening, and Windows packaging.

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

### Phase 4: AI Agent Foundation (LangGraph + Initial Ollama Runtime) *(Confirmed — Complete; LLM Runtime Amended by ADR-0005)*
**Goal**: Introduce safe, inspectable AI orchestration strictly on top of Application Services.
- Implemented async Ollama HTTP adapter (`modules/agent/ollama_client.py`) with `/api/v1/agent/ollama/health` and graceful offline fallback.
- Wired `AsyncSqliteSaver` on isolated `agent_checkpoints.db` (`modules/agent/graph.py`) with LangGraph `interrupt(...)` / `Command(resume=...)` workflow (`retrieve_context → plan_and_propose → risk_and_approval_gate → execute_approved → finalize`).
- Implemented typed Agent Tools (`modules/agent/tools.py`) calling Application Services exclusively (no direct DB access, `D-Block` rejecting all `Hard Delete` tools, `tier1`/`tier2` classification, and mandatory `pending_review` for `propose_memory`).
- Implemented REST + SSE (`run_id`) endpoints (`modules/agent/runner.py`, `router.py`) and React `fetch()` + `ReadableStream` SSE client (`apps/desktop/src/api/client.ts`), `AgentView` (Conversations, Ollama status, Proposal Review Card `G-A` with per-item toggles & reload recovery, Cancel), and `Agent Action Logs` + Group Undo in `AuditUndoView`.
- **Exit Criteria Met**: Verified end-to-end with 27/27 backend `pytest`, `ruff`, strict `mypy` (50 files), and 6/6 frontend `vitest`, `eslint`, `tsc --noEmit`, and `vite build`.

---

### Phase 4.5: LLM Runtime Migration to Google Gemini API (BYOK) & Credential Storage *(Confirmed per ADR-0005 — Complete)*
**Goal**: Replace local Ollama with Google Gemini API (`gemini-3.5-flash-lite` default) via `httpx` and store the user's API key securely in Windows Credential Manager (`keyring`), while preserving 100% local-first SQLite storage and offline deterministic workspace functionality.
- Added `keyring` and `tzdata` (for Windows IANA timezone support) to `apps/backend/pyproject.toml` and implemented `shared/secrets.py` (`SecretStoreProtocol`, `KeyringSecretStore` under Windows Credential Manager service `Orbito` / `gemini_api_key`, `InMemorySecretStore`, `mask_api_key`, `scrub_secret`).
- Added Alembic migration `0002_replace_ollama_with_llm_preferences.py` (`batch_alter_table`: `ollama_base_url`/`ollama_model` → `llm_base_url`/`llm_model` with Gemini defaults and reversible `downgrade`).
- Updated `modules/preferences/` (`GET` returns `llm_api_key_configured` + `llm_api_key_masked`; added `PUT`/`DELETE /api/v1/preferences/llm-api-key`; zero raw keys persisted in SQLite or logs).
- Replaced `modules/agent/ollama_client.py` with `modules/agent/llm_client.py` (`LLMClientProtocol`, `LLMUnavailableError`, `GeminiHttpClient` using `x-goog-api-key` header, `responseMimeType: "application/json"`, Gemini 2.5 thought-part filtering, and secret scrubbing); updated health route to `GET /api/v1/agent/llm/health`.
- Hardened `modules/agent/graph.py`: injected `current_date` (`YYYY-MM-DD` per `user_preferences.timezone`) and `blocking_task_ids`/`goals`/`milestones` into `retrieve_context`, read API keys only at call time (never serialized into `agent_checkpoints.db`), and documented exact valid enums + `YYYY-MM-DD` / UUID grounding rules in `SYSTEM_PROMPT`.
- Updated `apps/desktop` (`PreferencesView`, `AgentView`, `App.tsx`, `api/client.ts`, `api/types.ts`) for Gemini model presets, masked Windows Credential Manager key management, on-demand Test Connection, and privacy disclosure.
- **Exit Criteria Met**: Verified Alembic `0001 → 0002 → -1 → head` roundtrip, 30/30 backend `pytest`, clean `ruff`, strict `mypy` (51 files), live Windows Credential Manager (`WinVaultKeyring`) roundtrip, and 8/8 frontend `vitest`, `eslint`, `tsc --noEmit`, and `vite build`.

---

### Phase 5: Hardening, UI/UX Polish & Windows Packaging *(Planned — Follows Phase 4.5)*
**Goal**: Make Orbito dependable, non-IT friendly, and distributable as a Windows desktop installer, grounded in the pre-Phase 5 Gemini 3.5 evaluation ([`agent-eval-gemini-baseline.md`](./agent-eval-gemini-baseline.md)). Detailed blueprint: [`docs/development/phase-5-implementation-plan.md`](./phase-5-implementation-plan.md).
- **Phase 5A — Backend & Agent Hardening**: Fix SQLite FTS5 `AND → OR` + active preference/constraint memory retrieval (`TC-02`), compact `context_json` + bounded HTTP `429` auto-retry (`TC-11`), add real-time SSE streaming of `assistant_message` via Gemini `:streamGenerateContent` (`TC-01`), tune prompt for missing dates & auto conversation titling (`TC-04`, `UX-04`), and localize execution/error messages into clear non-IT Vietnamese (`TC-08`, `TC-17`).
- **Phase 5B — UI/UX Polish (`apps/desktop`)**: Fix vertical/horizontal chat layout overflow + auto-scroll + `Shift+Enter` `<textarea>` + safe Markdown rendering (`UX-03`), optimistic user message display on send (`UX-04`), zero-friction auto-titled conversations with scope badges & delete confirmation (`UX-04`), per-conversation pending approval badges + reload alert banner (`UX-05`), and grouped non-IT Vietnamese Audit/Undo logs (`UX-06`).
- **Phase 5C — Windows Desktop Packaging**: Confirm Python sidecar bundling choice (PyInstaller `onedir` recommended vs. `python-build-standalone`), wire release sidecar detection in `src-tauri/src/backend.rs` and `tauri.conf.json`, add `scripts/build-windows.ps1`, and validate clean Windows install + zero zombie backend processes.
- **Exit Criteria**: Passing full backend (`pytest`, `ruff`, strict `mypy`), frontend (`vitest`, `eslint`, `tsc --noEmit`, `vite build`), Rust (`cargo test`), 24/24 re-verified Gemini + UI/UX evaluation checklist, and clean Windows installer build.

---

## 3. Future Roadmap Horizon (Out of Initial Scope)

- **Post-MVP Semantic Memory Retrieval**: Upgrade `memories` retrieval from SQLite FTS5 to embedding models + vector search.
- **Optional Multi-Provider LLM Support**: Re-introduce local Ollama or additional OpenAI-compatible providers behind `LLMClientProtocol` if ever needed.
- **Inline Proposal Card Editing**: Allow editing individual fields inside Proposal Cards before execution.
- **Option A Cloud Identity**: Optional cloud sign-in kept completely separate from local SQLite tables.
- **Local Export / Backup & Sync**: User-triggered export/import, optional backup strategies, or cross-device sync via future ADRs.
- **Extended Agent Capabilities**: Additional local tools and optional external integrations governed by the same risk framework.
