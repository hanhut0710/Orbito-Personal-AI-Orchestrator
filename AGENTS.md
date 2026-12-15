# Orbito — AI Coding Agent Instructions

> Primary entry point for AI coding agents working in the **Orbito** repository.

## 1. Project Identity

**Orbito** is a local-first desktop **Personal Project Execution Agent** powered by LangGraph and the Google Gemini API (BYOK, per `ADR-0005`). It helps individuals manage goals, projects, milestones, and daily tasks through a structured software product—not a standalone chatbot wrapper.

Confirmed stack and scope details live in [`.agents/rules/project-context.md`](.agents/rules/project-context.md).

## 2. Mandatory Architectural Constraints

Never violate these confirmed decisions without explicit human approval:

1. **Local-First Primary Storage**: SQLite is the primary database for all local application data. All non-AI workspace workflows must work completely offline without cloud storage, cross-device sync, or cloud backup infrastructure in the initial scope.
2. **Modular Monolith & Hybrid Desktop**: Tauri 2 hosts the desktop runtime, React + TypeScript provides the UI over REST APIs, FastAPI owns business logic and application services, and LangGraph + Google Gemini API (BYOK, with API key stored in Windows Credential Manager via `keyring`) power AI workflows.
3. **Identity Separation (Option A)**: Local-first data stays strictly separate from future Cloud Identity. Do not introduce cloud auth/database dependencies in the initial scope, and never create foreign keys across separate databases.
4. **No Direct Agent DB Access**: The AI agent must **never** read or mutate SQLite tables directly. All agent operations must flow through:
   `Agent → Tools → Application Services → Persistence Layer → SQLite`.
5. **Credential Hygiene (ADR-0005)**: Never store user LLM API keys in SQLite (`orbito.db`), log files, or URL query parameters, and never return raw API keys in REST API responses. Store the Gemini API key in Windows Credential Manager via `keyring` (`SecretStoreProtocol`).

## 3. Standard Development Workflow

Follow this four-stage workflow for every non-trivial task:

1. **Analyze**: Read relevant rules, docs, and existing code before proposing or editing anything. Verify what actually exists in the repository; never invent dependencies, APIs, files, or behaviors.
2. **Plan**: Before complex, multi-file, architectural, or schema changes, outline the proposed plan, trade-offs, affected files, and verification strategy. Pause for human approval when required (see Section 5).
3. **Implement**: Make minimal, maintainable, well-scoped changes that respect established module boundaries. Avoid speculative abstractions. Explain important technical decisions clearly so the codebase remains understandable and educational.
4. **Verify**: Validate every change through real tests, linters, type checks, or file/command inspection. Never claim success without concrete verification evidence; report what was checked and any gaps honestly.

## 4. Handling Uncertainty & Missing Requirements

- Distinguish explicitly between **Confirmed Decisions**, **Proposed Designs**, **Unresolved Questions**, and **Future Considerations**.
- Never present an assumption as a confirmed requirement.
- When requirements are ambiguous or incomplete:
  - For minor, reversible local details: state your assumption clearly before proceeding.
  - For anything affecting architecture, data model, security, agent autonomy, or scope: stop, document the options and trade-offs, and ask for human approval.

## 5. Mandatory Human Approval Gates

Stop and request explicit human approval before:

- Changing any confirmed technology stack choice or architectural decision.
- Introducing cloud services, authentication infrastructure, sync, or backup systems.
- Finalizing or altering core database schemas, foreign-key semantics, or Alembic migrations with breaking impact.
- Adding new third-party dependencies, frameworks, or external network integrations.
- Expanding AI agent autonomy, loosening risk/approval gates, or allowing destructive/irreversible agent actions without confirmation.
- Expanding project scope beyond the active roadmap phase.

## 6. Project Rules & Documentation Map

### Antigravity Rules (`.agents/rules/`)

- [`.agents/rules/project-context.md`](.agents/rules/project-context.md) — Confirmed product scope, technology stack, and core domain overview (`always_on`).
- [`.agents/rules/architecture-principles.md`](.agents/rules/architecture-principles.md) — Modular monolith boundaries, local-first invariants, identity separation, and ADR rules.
- [`.agents/rules/coding-standards.md`](.agents/rules/coding-standards.md) — Engineering principles, code quality, educational clarity, dependency discipline, and verification standards.
- [`.agents/rules/ai-agent-engineering.md`](.agents/rules/ai-agent-engineering.md) — LangGraph orchestration, tool contracts, risk assessment, human-in-the-loop approvals, and audit logging.

### Technical Documentation (`docs/`)

- [`docs/product/project-overview.md`](docs/product/project-overview.md) — Product vision, target user, and boundaries.
- [`docs/product/product-requirements.md`](docs/product/product-requirements.md) — Functional and non-functional requirements by confirmation status.
- [`docs/architecture/system-architecture.md`](docs/architecture/system-architecture.md) — Hybrid desktop modular monolith design, data flows, and trade-offs.
- [`docs/architecture/decisions/README.md`](docs/architecture/decisions/README.md) — Architecture Decision Record (ADR) index and template.
- [`docs/database/erd.md`](docs/database/erd.md) — Initial conceptual domain model and unresolved schema questions.
- [`docs/development/development-roadmap.md`](docs/development/development-roadmap.md) — Phased implementation roadmap and phase exit gates.
