# ADR-0002: Repository Layout and Backend Modular Monolith Organization

- **Status**: Confirmed
- **Date**: 2026-12-12
- **Decision Makers**: Project Owner (User) & Architecture Review

## Context

Orbito combines two distinct runtimes—a Tauri 2 + React + TypeScript desktop frontend and a Python + FastAPI + LangGraph backend—inside a single repository. Before initializing projects in Phase 2 and Phase 3, we needed to confirm the top-level directory layout and how the FastAPI Modular Monolith is structured internally across 11 domain tables, an Undo engine, and the AI agent subsystem.

## Options Considered

1. **Top-Level Layout**:
   - *Flat root (`frontend/`, `src-tauri/`, `backend/`)*: shorter paths, but separating `frontend/` and `src-tauri/` fights Tauri 2's default structure and clutters the root if shared packages/scripts are added.
   - *Apps monorepo (`apps/desktop` + `apps/backend`) (Chosen)*: keeps `src-tauri/` natively inside `apps/desktop/`, isolates Node/Rust and Python toolchains cleanly, and leaves room for future `packages/` (e.g., generated OpenAPI TypeScript clients).
2. **Backend Internal Structure**:
   - *Package-by-Layer (`api/`, `schemas/`, `services/`, `repositories/`, `models/`)*: familiar for small apps, but blurs domain boundaries as the codebase grows and makes cross-domain repository coupling hard to spot.
   - *Package-by-Module / Vertical Domain Slices (Chosen)*: groups each domain's router, Pydantic schemas, Application Service, repository, and ORM models together, reinforcing strict Modular Monolith boundaries.

## Decision

1. **Top-Level Monorepo Layout (`apps/`)**:
   ```text
   orbito/
   ├── apps/
   │   ├── desktop/        # React + TypeScript + Vite + src-tauri/ (Tauri 2)
   │   └── backend/        # Python + FastAPI + SQLAlchemy 2 + Alembic + LangGraph + tests/
   ├── docs/
   └── .agents/
   ```
2. **Backend Modular Monolith Structure (Package-by-Module)**:
   ```text
   apps/backend/src/orbito/
   ├── modules/
   │   ├── planning/        # goals, projects, milestones, tasks, task_dependencies
   │   ├── preferences/     # singleton user_preferences
   │   ├── conversations/   # conversations, conversation_messages, summaries
   │   ├── memories/        # human-in-the-loop memories & FTS retrieval
   │   ├── audit/           # user_action_logs, agent_action_logs, undo engine
   │   └── agent/           # LangGraph workflows, nodes, typed tools, Ollama adapter
   └── shared/              # DB engine/session, Base ORM, UUIDv7, UTC clock, errors, auth middleware
   ```
3. **Module Boundary & Contract Rules**:
   - Cross-module calls must go through public Application Services (`service.py`), never by importing another module's `repository.py` directly.
   - ORM models across modules are registered in a centralized metadata module imported by Alembic `env.py` so migrations detect all 11 tables cleanly without circular imports.
   - FastAPI's generated OpenAPI schema serves as the single source of truth for the REST API contract consumed by `apps/desktop`.

## Consequences

- **Positive**: Clear runtime isolation between desktop and backend; strict Modular Monolith encapsulation; high locality for both human developers and AI coding agents; straightforward path to generate typed TypeScript API clients from OpenAPI.
- **Negative / Trade-offs**: Slightly deeper file paths (`apps/backend/src/orbito/modules/...`); requires discipline to maintain a central model registry for Alembic and avoid circular imports across module `models.py`.
- **Follow-up Actions**: Update `docs/architecture/system-architecture.md` and use this exact layout when scaffolding Phase 2 (`apps/backend`) and Phase 3 (`apps/desktop`).
