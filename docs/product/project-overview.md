# Orbito — Project Overview

> **Document Status**: Foundation Draft  
> This document separates **Confirmed Decisions**, **Proposed Designs**, **Unresolved Questions**, and **Future Considerations** so assumptions are never treated as settled requirements.

---

## 1. Confirmed Product Identity

- **Project Name**: Orbito
- **Product Category**: Personal Project Execution Agent
- **Form Factor**: Local-first desktop application powered by local LLMs (Ollama)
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
- **Local-First Ownership**: User work data lives locally in SQLite and remains usable without relying on cloud services.

---

## 2. Confirmed Scope Boundaries

### Included in Initial Direction
- Local-first desktop app using Tauri 2, React + TypeScript, Python + FastAPI, SQLAlchemy 2, Alembic, SQLite, Pydantic, LangGraph, and Ollama.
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

## 4. Unresolved Questions

The following product questions need human confirmation before MVP feature design:

1. **Primary Daily Workflow**: What is the user's "home" view on launch (e.g., Today's Execution Dashboard, Active Projects Board, or Split Workspace + Agent Panel)?
2. **Agent Autonomy Defaults**: Which low-risk operations (if any) may execute automatically versus always requiring one-click confirmation?
3. **Memory UX**: How visible and editable should `Memories` be to the user (explicit confirmation before saving vs. automatic extraction with review/delete controls)?
4. **Offline/Model Setup UX**: How should Orbito guide a user who has not yet installed Ollama or downloaded a local model?
5. **Target Local Model Baseline**: What minimum Ollama model class (e.g., 7B–8B vs. 14B+ parameter models) should Orbito target for reliable structured tool calling?

---

## 5. Future Considerations

Capabilities intentionally deferred beyond the initial local-first scope:

- **Cloud Identity Activation (Option A)**: Optional cloud login/account identity kept strictly separate from local SQLite tables.
- **Backup & Export**: Local export/import (e.g., JSON/Markdown) or optional user-controlled backups.
- **Multi-Device Sync**: Conflict-aware synchronization across devices if ever approved in a later phase.
- **External Integrations**: Calendar, Git/issue tracker, or notification integrations.
- **Cloud LLM Fallback**: Optional bring-your-own-key cloud model providers alongside Ollama.
