# Architecture Decision Records (ADRs)

This directory stores **Architecture Decision Records (ADRs)** for Orbito. ADRs preserve *why* significant technical decisions were made, what alternatives were considered, and what trade-offs were accepted.

---

## When an ADR Is Required

Create a new ADR (and obtain human approval before implementing) whenever a change significantly impacts:

- Core technology stack or runtime dependencies.
- Modular monolith boundaries or desktop-to-backend communication protocols.
- Database schema architecture, persistence engine settings, or migration strategy.
- Security boundaries, local IPC authentication, or identity separation (Option A).
- AI agent execution safety, risk-tier policies, approval flows, or memory architecture.

---

## ADR Lifecycle Statuses

- **`Proposed`** — Drafted with options and trade-offs; awaiting human review.
- **`Confirmed`** — Approved and active; must not be reversed without a superseding ADR.
- **`Superseded`** — Replaced by a newer confirmed ADR (always link to the replacement).
- **`Rejected`** — Considered and intentionally not adopted (kept to prevent revisiting dead ends).

---

## ADR Index

### Foundational Baseline Decisions (Phase 0)

Documented in [`docs/architecture/system-architecture.md`](../system-architecture.md):

| Decision | Status | Summary |
|---|---|---|
| Local-First Modular Monolith | Amended by ADR-0005 | Tauri 2 + React/TS + FastAPI + SQLAlchemy 2 + Alembic + SQLite + Pydantic + LangGraph + Google Gemini API (BYOK, replacing Ollama per ADR-0005); SQLite remains local-first with no cloud sync or backup in initial scope. |
| Option A: Local-First + Cloud Identity | Confirmed | Keep future cloud identity strictly separate from local SQLite application data; no cross-database foreign keys; no cloud identity infra in initial scope. |
| Tool-Mediated AI Agent Execution | Confirmed | Agent never accesses SQLite directly; all operations flow through `Agent → Tools → Application Services → Persistence Layer → SQLite` with validation, risk checks, and approval gates. |

### Numbered ADRs (Phase 1 Sign-Off & Amendments)

| ADR | Status | Date | Summary |
|---|---|---|---|
| [ADR-0001](./0001-database-domain-schema-and-undo.md) | Confirmed *(Amended by ADR-0005)* | 2026-12-12 | MVP database & domain schema (11 tables in `orbito.db` + separate `agent_checkpoints.db`), flexible hierarchy with Composite FK, Archive-first + `ON DELETE RESTRICT`, strict DAG `task_dependencies`, cross-conversation summaries, human-in-the-loop `memories`, split `user_action_logs`/`agent_action_logs`, Scoped Reversible Undo, `UUIDv7`, and Singleton `user_preferences` (`ollama_*` columns amended by ADR-0005). |
| [ADR-0002](./0002-repository-and-modular-monolith-layout.md) | Confirmed | 2026-12-12 | Monorepo layout (`apps/desktop` + `apps/backend`), Package-by-Module backend vertical slices, cross-module `service.py` boundary, centralized Alembic model registry, and OpenAPI as API contract source of truth. |
| [ADR-0003](./0003-tauri-fastapi-lifecycle-and-local-ipc.md) | Confirmed | 2026-12-12 | Tauri 2 ↔ FastAPI Dev vs. Managed runtime modes, ephemeral port + 256-bit `ORBITO_AUTH_TOKEN`, `ORBITO_DATA_DIR`, strict CORS, Windows-first graceful shutdown (`POST /internal/shutdown` + watchdog), and Phase 5 packaging deferral. |
| [ADR-0004](./0004-agent-runtime-protocol-risk-and-memory-retrieval.md) | Confirmed *(Amended by ADR-0005)* | 2026-12-12 | REST + SSE with decoupled `run_id` and `fetch()` auth streaming, 4-tier Agent Risk Matrix (Tier 1 default-ask with preference toggle, `memories` always human-in-the-loop, Tier 3 `D-Block` no Hard Delete tool), Toggle Checklist batch approval (`G-A`), and Structured Filter + SQLite FTS5 memory retrieval (`M-FTS`). LLM runtime amended from Ollama to Gemini API by ADR-0005. |
| [ADR-0005](./0005-gemini-api-llm-runtime-and-credential-storage.md) | Confirmed *(Implemented)* | 2026-12-14 | Replace local Ollama runtime with Google Gemini API (BYOK, `gemini-3.5-flash-lite` default) called directly via `httpx` with native JSON mode; store Gemini API key securely in Windows Credential Manager via `keyring` (`SecretStoreProtocol`); migrate `user_preferences` `ollama_*` → `llm_*` via Alembic `0002`; preserve 100% local-first SQLite storage and offline deterministic workspace. |

---

## ADR Template

Copy this template into `NNNN-short-kebab-title.md` when proposing a new decision:

```markdown
# ADR-NNNN: <Short Decision Title>

- **Status**: Proposed | Confirmed | Superseded by ADR-XXXX | Rejected
- **Date**: YYYY-MM-DD
- **Decision Makers**: <Names / Roles>

## Context

What problem, constraint, or requirement prompted this decision?

## Options Considered

1. **Option 1**: Summary, pros, cons.
2. **Option 2**: Summary, pros, cons.

## Decision

What is the chosen (or proposed) option, and why?

## Consequences

- **Positive**: Expected benefits.
- **Negative / Trade-offs**: Accepted limitations or costs.
- **Follow-up Actions**: Required changes to rules, docs, or code once confirmed.
```
