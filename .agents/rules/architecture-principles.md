---
trigger: model_decision
description: "Apply when designing modules, APIs, service boundaries, database persistence, desktop-backend integration, identity boundaries, or documenting architectural decisions in Orbito."
---

# Orbito Architecture Principles

## 1. Modular Monolith Structure

- Organize the backend as a **Modular Monolith** inside FastAPI: clear domain modules with explicit service interfaces, deployed as a single local backend process.
- Avoid premature microservices, message brokers, or distributed infrastructure.
- Keep module boundaries clean: cross-module interactions should go through public application services rather than reaching into another module's persistence internals.

## 2. Layered Dependency Direction

Enforce unidirectional dependencies across backend layers:

1. **Interface Layer** (FastAPI REST routers, Pydantic request/response schemas, LangGraph agent tools) → calls Application Services only.
2. **Application Service Layer** (use cases, orchestration, authorization/policy checks, transaction boundaries, action logging) → calls Domain logic and Persistence abstractions.
3. **Persistence Layer** (repositories / data access abstraction using SQLAlchemy 2) → communicates with SQLite.

Rules:
- FastAPI route handlers must remain thin: validate input with Pydantic, delegate business logic to Application Services, and map outputs/errors to HTTP responses.
- Never place business rules directly inside SQLAlchemy models, Alembic migrations, React components, or LangGraph prompt strings.

## 3. Hybrid Desktop & Frontend Integration

- **Tauri 2** owns the desktop shell, OS integration, and local backend process lifecycle.
- **React + TypeScript** communicates with **FastAPI** via versioned, well-typed REST APIs (Pydantic schemas as the backend contract source of truth).
- Do not bypass FastAPI by letting the frontend or Tauri Rust layer mutate the SQLite database directly.

## 4. Local-First & Identity Separation (Option A)

- **Local-First Invariant**: Core domain workflows (goals, projects, milestones, tasks, local AI execution) must function completely offline once local models are available in Ollama.
- **Option A — Local-First + Cloud Identity**:
  - Treat any future cloud identity (user account/auth tokens) as strictly decoupled from local SQLite application data.
  - Never create foreign keys across separate databases.
  - Do not introduce cloud database clients, auth providers, or sync state into local domain models unless explicitly approved.

## 5. Persistence & Schema Evolution

- SQLAlchemy 2 (typed ORM style) and Alembic are the sole supported persistence and migration tools for SQLite.
- Design repositories or persistence abstractions so business services do not scatter raw SQL queries across the codebase.
- Treat the current ERD (`docs/database/erd.md`) as an initial conceptual model; resolve open relationship and lifecycle questions before generating initial migrations.

## 6. Architecture Decision Records (ADRs)

- Whenever a decision significantly affects module boundaries, persistence design, API contracts, security, desktop lifecycle, or AI execution semantics, document the context, options, trade-offs, and status under `docs/architecture/decisions/`.
- Never silently alter a confirmed architectural decision; propose an ADR update and request human approval first.
