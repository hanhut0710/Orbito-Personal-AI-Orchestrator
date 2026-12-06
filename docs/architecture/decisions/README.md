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

## Foundational Confirmed Decisions (Baseline)

The following decisions were confirmed during project initialization and are documented in [`docs/architecture/system-architecture.md`](../system-architecture.md). Individual numbered ADRs (`0001-...`, `0002-...`) should be added here as new architectural choices are proposed or when any foundational decision needs deeper operational detail.

| Decision | Status | Summary |
|---|---|---|
| Local-First Modular Monolith | Confirmed | Tauri 2 + React/TS + FastAPI + SQLAlchemy 2 + Alembic + SQLite + Pydantic + LangGraph + Ollama; no cloud sync or backup in initial scope. |
| Option A: Local-First + Cloud Identity | Confirmed | Keep future cloud identity strictly separate from local SQLite application data; no cross-database foreign keys; no cloud identity infra in initial scope. |
| Tool-Mediated AI Agent Execution | Confirmed | Agent never accesses SQLite directly; all operations flow through `Agent → Tools → Application Services → Persistence Layer → SQLite` with validation, risk checks, and approval gates. |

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
