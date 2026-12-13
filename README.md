# Orbito — Personal Project Execution Agent

**Orbito** is a local-first desktop application powered by local LLMs (Ollama) that helps individuals manage **goals, projects, milestones, and daily tasks**. Designed as a structured execution product rather than a standalone chatbot, Orbito combines a deterministic desktop workspace with a risk-aware AI agent that understands intent, retrieves relevant context, proposes actions, executes user-approved operations, and tracks progress.

> **Current Status**: **Phase 2 Complete — Backend Core & Persistence Layer**  
> The FastAPI modular monolith (`apps/backend`), 11-table SQLite schema + Alembic migrations, SQLite FTS5 memory retrieval, DAG task dependencies, and Scoped Reversible Undo engine are implemented and verified. Next up: **Phase 3 — Desktop Shell & Deterministic Workspace UI (`apps/desktop`)**.

---

## Confirmed Technology Stack

| Layer | Technology |
|---|---|
| Desktop runtime | Tauri 2 |
| Frontend | React + TypeScript |
| Backend | Python + FastAPI |
| ORM | SQLAlchemy 2 |
| Database migrations | Alembic |
| Local database | SQLite |
| Data validation | Pydantic |
| Agent orchestration | LangGraph |
| Local LLM runtime | Ollama |

---

## Core Architectural Guardrails

- **Local-First Modular Monolith**: SQLite is the primary local database; core features operate without cloud dependencies. No cross-device sync or backup infrastructure in initial scope.
- **Identity Separation (Option A)**: Local application data stays strictly separate from future Cloud Identity. No cloud identity infrastructure in initial scope and no cross-database foreign keys.
- **Tool-Mediated AI Execution**: The AI agent never accesses SQLite directly. All data operations flow through:
  `Agent → Tools → Application Services → Persistence Layer → SQLite`.

---

## Repository Structure

```text
.
├── AGENTS.md                                # Primary entry point for AI coding agents
├── .agents/
│   ├── rules/
│   │   ├── project-context.md               # Always-on product scope & confirmed stack
│   │   ├── architecture-principles.md       # Modular monolith, local-first, & ADR rules
│   │   ├── coding-standards.md              # Engineering quality, typing, & verification rules
│   │   └── ai-agent-engineering.md          # LangGraph, Ollama, tool, risk, & approval rules
│   └── skills/                              # Reserved for future project-specific skills
├── docs/
│   ├── product/
│   │   ├── project-overview.md              # Vision, philosophy, scope, & open product questions
│   │   └── product-requirements.md          # Confirmed, proposed, unresolved, & future requirements
│   ├── architecture/
│   │   ├── system-architecture.md           # Hybrid desktop architecture & data flows
│   │   └── decisions/
│   │       └── README.md                    # ADR guidelines, template, & baseline index
│   ├── database/
│   │   └── erd.md                           # Initial conceptual domain model & open schema questions
│   └── development/
│       └── development-roadmap.md           # Phased implementation roadmap & exit gates
└── README.md
```

---

## Key Documents

- **AI Agent Entry Point**: [`AGENTS.md`](AGENTS.md)
- **Product Vision & Requirements**: [`docs/product/project-overview.md`](docs/product/project-overview.md), [`docs/product/product-requirements.md`](docs/product/product-requirements.md)
- **System Architecture & ADRs**: [`docs/architecture/system-architecture.md`](docs/architecture/system-architecture.md), [`docs/architecture/decisions/README.md`](docs/architecture/decisions/README.md)
- **Initial Conceptual ERD**: [`docs/database/erd.md`](docs/database/erd.md)
- **Development Roadmap**: [`docs/development/development-roadmap.md`](docs/development/development-roadmap.md)
