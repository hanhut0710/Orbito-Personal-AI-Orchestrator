# ADR-0004: AI Agent Runtime Protocol, Risk Tiers, Batch Approval, and Memory Retrieval

- **Status**: Confirmed *(Partially amended by [ADR-0005](./0005-gemini-api-llm-runtime-and-credential-storage.md) replacing Ollama with Google Gemini API BYOK)*
- **Date**: 2026-12-12
- **Decision Makers**: Project Owner (User) & Architecture Review

## Context

Orbito runs LangGraph workflows backed by local LLMs via Ollama, where inference and tool-calling runs can take 5–30+ seconds and must pause for human-in-the-loop approval before mutating user state. We needed to confirm: (1) the frontend-to-agent transport protocol, (2) the agent risk and approval policy, (3) batch proposal UX granularity, and (4) MVP memory retrieval architecture.

## Options Considered

1. **Frontend ↔ Agent Protocol**:
   - *WebSockets*: unnecessary bidirectional state/reconnect complexity alongside REST CRUD.
   - *HTTP Polling*: simple, but poor UX during long local Ollama generations and adds redundant read load.
   - *REST API + Server-Sent Events (SSE) with decoupled `run_id` (Chosen)*: aligns with confirmed REST architecture, streams progress/tokens smoothly, and stays resilient to UI reloads.
2. **Agent Risk & Deletion Policy**:
   - *Auto-approve low-risk writes by default* vs. *Default-ask for all writes with opt-in preference toggle for Tier 1 (Chosen)*.
   - *Allow Agent Hard Delete with double confirm* vs. *Block Agent Hard Delete entirely in MVP (`D-Block`, Chosen)*.
3. **Batch Approval UX**:
   - *Inline field editing of every unsaved item inside Proposal Cards in MVP* vs. *Approve All / Reject All + Individual Item Toggle Checklist (`G-A`, Chosen)*.
4. **Memory Retrieval in MVP**:
   - *Local Ollama embeddings + SQLite vector extension in MVP*: adds a second local model (RAM/VRAM pressure), re-indexing complexity, and extra dependencies.
   - *Structured Filters + SQLite FTS5 (`M-FTS`, Chosen)*: zero extra models/extensions, sub-5ms deterministic retrieval, clean upgrade path to local embeddings later.

## Decision

1. **REST API + SSE with Decoupled `run_id` (`T-A`)**:
   - `POST /api/v1/conversations/{id}/runs` creates a run and starts LangGraph execution asynchronously.
   - `GET /api/v1/agent/runs/{run_id}/events` streams typed SSE events (`status_changed`, `tool_started`, `tool_finished`, `token_delta`, `approval_required`, `run_completed`, `run_failed`).
   - React consumes SSE via `fetch()` + `ReadableStream` (not native `EventSource`) so it can attach `ORBITO_AUTH_TOKEN` per ADR-0003.
   - `POST /api/v1/agent/runs/{run_id}/decision` submits approval/rejection decisions to resume interrupted runs; `POST /api/v1/agent/runs/{run_id}/cancel` cancels in-flight Ollama/graph tasks.
   - Pending approval state and proposals are persisted in SQLite (`agent_action_logs` + `agent_checkpoints.db`) so reloading the UI restores pending Proposal Review Cards via standard REST `GET`.
2. **Four-Tier Agent Risk Policy & `D-Block` for Hard Delete**:
   - **Tier 0 (Read-Only)**: Automatic execution (goals, projects, milestones, tasks, dependencies, `conversations.summary`, active `memories`, preferences, rollups).
   - **Tier 1 (Single Low-Risk Additive Write)**: **Requires user approval by default**. Users may opt in to auto-approve Tier 1 writes via `user_preferences.default_approval_mode` (backed by MVP Undo). **Exception**: `memories` creation/activation always remains strictly Human-in-the-Loop (`pending_review → active`) regardless of the Tier 1 toggle.
   - **Tier 2 (Modifying / Bulk / Structural / Archive / Dependency Unlink)**: **Always requires explicit user approval** via LangGraph interrupt.
   - **Tier 3 (Destructive / Irreversible `Hard Delete`) — `D-Block`**: **No `Hard Delete` tool is exposed to the AI agent in MVP.** The agent may only propose `Archive`; permanent deletion is exclusively a manual UI action.
3. **Batch Approval Granularity (`G-A`)**:
   - Multi-step proposals grouped by `proposal_group_id` support **Approve All**, **Reject All**, and **Toggle Individual Items** (with dependency checks when deselecting a parent item in the batch). Inline per-field editing inside Proposal Cards is deferred beyond MVP.
4. **MVP Context & Memory Retrieval (`M-FTS`)**:
   - MVP retrieval combines structured SQL filters (`memories` where `status = 'active'` and `project_id = current_project OR project_id IS NULL`; recent `conversations.summary`; relevant `tasks` windows) with **SQLite FTS5** keyword search.
   - Local embedding models and vector search are explicitly deferred to a post-MVP version behind the `memories` service interface so upgrading later requires no agent/UI rewrite.

## Consequences

- **Positive**: Strong human-in-the-loop safety aligned with local LLM reliability; zero chance of irreversible AI hard-deletes in MVP; smooth streaming UX resilient to page reloads; lightweight local footprint without running a second embedding model in MVP.
- **Negative / Trade-offs**: React needs a lightweight `fetch`-based SSE parser to pass auth headers; users cannot inline-edit individual fields directly inside Proposal Cards in MVP (must edit after approval or ask the agent to revise); keyword/FTS5 search is less tolerant of synonyms than semantic embeddings until the post-MVP upgrade.
- **Follow-up Actions**: Update `docs/architecture/system-architecture.md` and `docs/product/product-requirements.md` to reflect these confirmed policies; implement FTS5 indexing in Phase 2 and the SSE/interrupt runtime in Phase 4.
