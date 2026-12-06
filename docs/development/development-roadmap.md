# Orbito — Development Roadmap

> **Document Status**: Proposed Phased Roadmap  
> Phase 0 is **Confirmed** (current scope). Subsequent phases, milestones, and sequencing are **Proposed** and require human review before advancing.

---

## 1. Guiding Delivery Principles (Confirmed)

- **Foundation Before Code**: Establish clear architecture, rules, domain contracts, and approval gates before scaffolding frameworks.
- **Product Before Chatbot**: Build a dependable local-first project execution core first; layer AI orchestration cleanly on top of real Application Services.
- **Verify Every Phase**: Each phase must end with concrete, verifiable exit criteria (tests, migrations, contract checks, or end-to-end validation).
- **Respect Initial Scope**: Do not pull cloud identity, multi-device sync, or backup infrastructure into early phases without explicit approval.

---

## 2. Proposed Delivery Phases

### Phase 0: AI Engineering Foundation *(Current — Confirmed Scope)*
**Goal**: Establish repository instructions, Antigravity rules, product/architecture/database documentation, and roadmap.
- Root `AGENTS.md` and modular `.agents/rules/*.md`.
- Core documentation under `docs/` separating Confirmed, Proposed, Unresolved, and Future items.
- **Exit Criteria**: All foundation files present, valid, non-contradictory, and zero application code or dependencies introduced.

---

### Phase 1: Design Alignment & Schema Sign-Off *(Proposed Next Phase)*
**Goal**: Resolve open product, architecture, and database questions before initializing codebases.
- Resolve key **Unresolved Questions** in [`docs/database/erd.md`](../database/erd.md), [`docs/product/product-requirements.md`](../product/product-requirements.md), and [`docs/architecture/system-architecture.md`](../architecture/system-architecture.md).
- Record confirmed architectural decisions as numbered ADRs in [`docs/architecture/decisions/`](../architecture/decisions/README.md):
  - Repository layout (`backend`, `frontend`, `tauri`).
  - Finalized MVP database schema and deletion/hierarchy rules.
  - Tauri-to-FastAPI lifecycle, port allocation, and local IPC security.
  - Agent risk-tier matrix and approval policy.
- **Exit Criteria**: Human sign-off on finalized MVP ERD, API boundary conventions, and risk/approval policy.

---

### Phase 2: Backend Core & Persistence Layer *(Proposed)*
**Goal**: Build the deterministic Python + FastAPI modular monolith and SQLite persistence layer—without AI complexity yet.
- Initialize FastAPI backend, SQLAlchemy 2, Alembic, and Pydantic configuration.
- Implement initial Alembic migration for confirmed domain tables.
- Implement Persistence repositories and Application Services for `Goals`, `Projects`, `Milestones`, `Tasks`, `Task Dependencies` (including cycle validation), `User Preferences`, and `Action Logs`.
- Expose typed REST APIs with automated unit and integration tests against SQLite.
- **Exit Criteria**: Clean Alembic upgrade/downgrade cycle, passing service/API test suite, and verified OpenAPI contract.

---

### Phase 3: Desktop Shell & Deterministic Workspace UI *(Proposed)*
**Goal**: Deliver a usable local-first desktop app before wiring the AI agent.
- Initialize Tauri 2 + React + TypeScript frontend.
- Wire Tauri lifecycle management for the local FastAPI backend and health check.
- Build core workspace views for managing `Goals → Projects → Milestones → Tasks`, `Task Dependencies`, progress rollups, and `User Preferences`.
- **Exit Criteria**: User can launch Orbito locally, manage the full task hierarchy offline, and persist data reliably in SQLite.

---

### Phase 4: AI Agent Foundation (LangGraph + Ollama) *(Proposed)*
**Goal**: Introduce safe, inspectable AI orchestration strictly on top of Application Services.
- Integrate Ollama health checks, model selection, and resilient error handling.
- Implement `Conversations`, `Memories`, and `Action Logs` services.
- Build typed read-only and write-proposal Agent Tools that call Application Services only (never SQLite directly).
- Implement LangGraph workflow with explicit intent understanding, context retrieval, structured action proposals, risk classification, and interrupt/resume user approval.
- Add Proposal Review UI and Action Log inspector in React.
- **Exit Criteria**: End-to-end verified flow where the agent retrieves real project context, proposes actions, pauses for user approval, executes approved operations through services, logs outcomes, and rejects/aborts cleanly when denied.

---

### Phase 5: Hardening, Evaluation & Usability Polish *(Proposed)*
**Goal**: Make Orbito dependable for daily personal execution.
- Prompt and tool-calling reliability evaluation across target local Ollama models.
- Edge-case verification (Ollama offline, malformed model output, concurrent UI + agent updates, dependency conflict handling).
- Packaging validation for desktop distribution.
- **Exit Criteria**: Documented local test suite, reliable offline fallback behavior, and verified desktop build.

---

## 3. Unresolved Sequencing Questions

1. **Vertical Slice vs. Layer-First**: Should Phases 2–3 be delivered backend-first (all core CRUD APIs, then UI) or via thin vertical slices (e.g., `Goals + Projects` end-to-end across FastAPI + React + Tauri first)?
2. **Test Tooling Preferences**: Confirm preferred test runners and linters before Phase 2 (e.g., `pytest` + `ruff` + `mypy`/`pyright` for Python; `vitest` + `eslint` for TypeScript).
3. **Target OS Priority**: Which desktop OS should be prioritized first for Tauri 2 packaging and local backend process management (Windows, macOS, Linux)?

---

## 4. Future Roadmap Horizon (Out of Initial Scope)

- **Option A Cloud Identity**: Optional cloud sign-in kept completely separate from local SQLite tables.
- **Local Export / Backup**: User-triggered export/import and optional backup strategies.
- **Sync Exploration**: Cross-device synchronization if ever prioritized via a future ADR.
- **Extended Agent Capabilities**: Additional local tools, richer memory indexing, and optional external integrations.
