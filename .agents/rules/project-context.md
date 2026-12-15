---
trigger: always_on
description: "Core Orbito product identity, confirmed technology stack, initial scope boundaries, and domain vocabulary."
---

# Orbito Project Context

## Product Summary

- **Project Name**: Orbito
- **Product Type**: Personal Project Execution Agent (local-first desktop application)
- **Core Purpose**: Help an individual plan and execute work across goals, projects, milestones, and daily tasks with an AI agent that understands intent, retrieves relevant context, proposes plans and actions, executes approved operations, and tracks progress.
- **Product Posture**: Orbito is a structured execution product with first-class UI and domain workflows—not merely a chat interface bolted onto an LLM.

## Confirmed Technology Stack

Do not substitute or add competing frameworks without explicit human approval:

| Layer | Confirmed Technology |
|---|---|
| Desktop runtime | Tauri 2 |
| Frontend | React + TypeScript |
| Backend | Python + FastAPI |
| ORM | SQLAlchemy 2 |
| Database migrations | Alembic |
| Local database | SQLite |
| Data validation | Pydantic |
| Agent orchestration | LangGraph |
| LLM runtime (BYOK) | Google Gemini API (REST via `httpx`, default `gemini-3.5-flash-lite`, per ADR-0005) |
| Secret storage | Windows Credential Manager (`keyring` via `SecretStoreProtocol`) |

## Confirmed Scope Boundaries

### In Scope (Confirmed Direction)
- Single-user local-first desktop execution powered by local SQLite storage and Google Gemini API (BYOK) for AI workflows (manual workspace remains 100% offline-capable).
- Structured management of the initial domain model:
  - Primary hierarchy: `Goals → Projects → Milestones → Tasks`
  - Supporting entities: `Task Dependencies`, `User Preferences`, `Conversations`, `Memories`, `Action Logs`
- AI-assisted planning, context retrieval, action proposal, risk-gated execution, and progress tracking.

### Out of Scope for Initial Implementation
- Cross-device data synchronization.
- Cloud backup infrastructure.
- Cloud identity infrastructure and cloud database dependencies (reserved under Option A for later phases unless explicitly requested).
- Multi-user collaboration or team tenancy.

## Knowledge Hygiene

When referencing project details, always separate:
1. **Confirmed Decisions** — explicitly approved stack and architectural constraints.
2. **Proposed Designs** — recommended structures awaiting approval or implementation.
3. **Unresolved Questions** — open design decisions requiring human input.
4. **Future Considerations** — deferred capabilities outside initial scope.
