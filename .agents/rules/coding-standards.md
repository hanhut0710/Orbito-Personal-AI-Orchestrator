---
trigger: model_decision
description: "Apply when writing, refactoring, reviewing, or testing Python, TypeScript, React, Rust/Tauri, SQL/Alembic code, or planning implementation changes in Orbito."
---

# Orbito Coding Standards & Engineering Discipline

## 1. Core Implementation Discipline

- **Understand Before Editing**: Inspect existing files, contracts, and documentation before writing code.
- **Minimal, Maintainable Changes**: Prefer small, focused edits over broad rewrites. Do not refactor unrelated code unless explicitly requested.
- **No Speculative Abstractions**: Avoid generic frameworks, factory hierarchies, or indirection layers until a concrete need exists.
- **Zero Fabrication**: Never invent libraries, package versions, API endpoints, environment variables, or helper functions. Verify that every symbol and dependency exists before referencing it.
- **Educational Clarity**: Write readable, self-explanatory code. When implementing non-obvious patterns or trade-offs, briefly explain *why* the approach was chosen rather than emitting opaque code.

## 2. Stack-Specific Conventions

### Python / FastAPI / SQLAlchemy 2 / Pydantic
- Use strict type annotations across function signatures, Pydantic schemas, and SQLAlchemy 2 mapped models (`Mapped[...]`, `mapped_column(...)`).
- Separate API schemas (Pydantic DTOs) from ORM persistence models; never return raw ORM objects directly across API boundaries without an explicit response schema.
- Keep database session lifecycle and transaction boundaries explicit and deterministic.
- Never allow hand-edited database schema drift; all schema changes must go through reviewed Alembic migrations once persistence is initialized.

### TypeScript / React
- Use strict TypeScript typing; avoid `any` unless strictly justified and isolated at an external boundary.
- Keep API client logic isolated from presentational components so backend contract changes are easy to trace.
- Reflect domain state (loading, error, pending approval, confirmed mutation) explicitly in the UI.

### Tauri 2 (Rust)
- Keep the Rust/Tauri layer minimal and focused on desktop lifecycle, backend process management, and OS-level capabilities.
- Do not duplicate backend domain logic in Rust.

## 3. Security & Data Integrity

- Validate all external and agent-supplied inputs with Pydantic before service execution.
- Use parameterized queries via SQLAlchemy; never construct SQL by string interpolation.
- Never hardcode secrets, tokens, or machine-specific absolute paths in source code or docs.
- Fail safely with clear, structured error responses rather than silently swallowing exceptions.

## 4. Verification & Evidence

- Every code or structural change must be verified through real execution (unit/integration tests, type checking, linting, or targeted inspection commands).
- Never claim tests pass or behavior works without actually running the relevant verification command and observing its output.
- If a check cannot be run in the current environment or phase, state clearly what was and was not verified.
