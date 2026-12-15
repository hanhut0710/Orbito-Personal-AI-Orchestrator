# Orbito — Project Overview

> **Document Status**: Updated for [ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md)  
> This document separates **Confirmed Decisions**, **Proposed Designs**, **Unresolved Questions**, and **Future Considerations** so assumptions are never treated as settled requirements.

---

## 1. Confirmed Product Identity

- **Project Name**: Orbito
- **Product Category**: Personal Project Execution Agent
- **Form Factor**: Local-first desktop application (SQLite storage) powered by LangGraph + Google Gemini API (BYOK, per [ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md))
- **Core Purpose**: Help an individual manage **goals, projects, milestones, and daily tasks** with an AI agent that can:
  1. Understand user intentions.
  2. Retrieve relevant personal project context.
  3. Assist with planning and task breakdown.
  4. Propose concrete actions.
  5. Execute user-approved operations through application services.
  6. Track execution progress over time.

### Core Product Philosophy (Confirmed)

Orbito must be built as a **real software product, not merely a chatbot interface**:

- **Structured Workspace First**: Users must be able to inspect, create, organize, and track goals, projects, milestones, and tasks directly in a reliable desktop UI—even without invoking the AI agent.
- **Agent as Execution Partner**: The AI agent enhances planning and execution by proposing structured changes against the real domain model, subject to validation, risk checks, and explicit user approval.
- **Local-First Ownership**: User work data lives locally in SQLite and all manual project execution workflows remain 100% usable offline; the AI agent connects externally only to Google Gemini API using the user's own API key (stored in Windows Credential Manager).

---

## 2. Confirmed Scope Boundaries

### Included in Initial Direction
- Local-first desktop app using Tauri 2, React + TypeScript, Python + FastAPI, SQLAlchemy 2, Alembic, SQLite, Pydantic, LangGraph, Google Gemini API (BYOK via `httpx`), and `keyring` (Windows Credential Manager).
- Single-user personal execution workflows centered on `Goals → Projects → Milestones → Tasks` plus supporting domain concepts (`Task Dependencies`, `User Preferences`, `Conversations`, `Memories`, `Action Logs`).
- Safe, auditable AI agent actions mediated strictly through Tools and Application Services.

### Explicitly Excluded from Initial Scope
- Cross-device data synchronization.
- Automated or cloud backup infrastructure.
- Cloud identity infrastructure and cloud database dependencies (Option A keeps identity decoupled and deferred until explicitly requested).
- Multi-user collaboration, shared workspaces, or team permissions.

---

## 3. Proposed Product Framing

> *The following product positioning details are proposed for discussion and have not yet been locked as formal requirements.*

### Target Persona (Proposed)
- Independent knowledge workers, developers, students, and builders managing multiple personal or professional projects who want:
  - Clear connection between long-term goals and daily execution.
  - Local privacy and offline availability.
  - Practical AI assistance that turns unstructured thoughts into concrete milestones and tasks without losing human control.

### Key Value Propositions (Proposed)
1. **Intent-to-Execution Bridge**: Convert high-level goals or rough notes into structured milestones, tasks, and dependencies.
2. **Context-Aware Daily Focus**: Surface what matters today based on milestones, blockers, dependencies, and user preferences.
3. **Trustworthy Automation**: Every AI proposal is transparent, risk-aware, reviewable before mutation, and logged for accountability.

---

## 4. Resolved Baseline Questions

1. **Primary Daily Workflow**: Implemented in Phase 3 (Today Execution Dashboard default launch view + Hierarchy, Memories, Audit/Undo, Agent, Preferences).
2. **Agent Autonomy Defaults**: Confirmed in [ADR-0004](../architecture/decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md) (Tier 1 default-ask with opt-in `auto_tier1`; `memories` always human-in-the-loop; Tier 2 always ask; Tier 3 `D-Block`).
3. **Memory UX**: Confirmed in [ADR-0001](../architecture/decisions/0001-database-domain-schema-and-undo.md) & [ADR-0004](../architecture/decisions/0004-agent-runtime-protocol-risk-and-memory-retrieval.md) (`pending_review → active/rejected` review queue + SQLite FTS5 search).
4. **LLM Runtime & Setup UX**: Confirmed in [ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md) — Google Gemini API (BYOK, default `gemini-3.5-flash-lite`) with API key stored securely in Windows Credential Manager via Preferences UI.

---

## 5. Future Considerations

Capabilities intentionally deferred beyond the initial local-first scope:

- **Cloud Identity Activation (Option A)**: Optional cloud login/account identity kept strictly separate from local SQLite tables.
- **Backup & Export**: Local export/import (e.g., JSON/Markdown) or optional user-controlled backups.
- **Multi-Device Sync**: Conflict-aware synchronization across devices if ever approved in a later phase.
- **External Integrations**: Calendar, Git/issue tracker, or notification integrations.
- **Additional LLM Providers**: Optional multi-provider support (e.g. local Ollama or OpenAI-compatible endpoints behind `LLMClientProtocol`) if needed in a later phase.
