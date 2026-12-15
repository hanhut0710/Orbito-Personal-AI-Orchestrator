# Orbito — Personal Project Execution Agent

**Orbito** is a local-first desktop application powered by LangGraph and the Google Gemini API (BYOK, per [ADR-0005](docs/architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md)) that helps individuals manage **goals, projects, milestones, and daily tasks**. Designed as a structured execution product rather than a standalone chatbot, Orbito combines a 100% offline-capable deterministic desktop workspace with a risk-aware AI agent that understands intent, retrieves relevant context, proposes actions, executes user-approved operations, and tracks progress.

> **Current Status**: **Phase 4.5 Complete — Google Gemini API (BYOK) & Windows Credential Manager Migration (ADR-0005)**  
> The FastAPI modular monolith (`apps/backend`), 11-table SQLite schema + Alembic migrations (`0001`–`0002`), SQLite FTS5 memory retrieval, DAG task dependencies, Scoped Reversible Undo engine, LangGraph + Google Gemini API runtime (`agent_checkpoints.db`, REST + SSE, `D-Block`, `G-A` Toggle Proposal Cards, Windows Credential Manager via `keyring`), React + TypeScript + Tailwind CSS Workspace UI, Tauri 2 Windows desktop shell (`apps/desktop/src-tauri`), and GitHub Actions CI are implemented and verified. Next up: **Phase 5 — Hardening, Gemini Evaluation & Windows Packaging**.

---

## Confirmed Technology Stack

| Layer | Technology |
|---|---|
| Desktop runtime | Tauri 2 |
| Frontend | React + TypeScript (+ Tailwind CSS v4) |
| Backend | Python + FastAPI |
| ORM | SQLAlchemy 2 |
| Database migrations | Alembic |
| Local database | SQLite (+ FTS5) |
| Data validation | Pydantic |
| Agent orchestration | LangGraph |
| LLM runtime (BYOK) | Google Gemini API (REST via `httpx`, default `gemini-3.5-flash-lite`) |
| Secret storage | Windows Credential Manager (`keyring`) |

---

## Running Locally (Dev Mode)

### Prerequisites
- **Python 3.12+** and **[`uv`](https://docs.astral.sh/uv/)** (for `apps/backend`)
- **Node.js 22+** and **npm** (for `apps/desktop`)

### 1. Start the Backend (FastAPI + SQLite)

**Windows (PowerShell):**
```powershell
cd apps/backend
uv sync
$env:ORBITO_DEV_MODE="true"
uv run alembic upgrade head
uv run uvicorn orbito.main:create_app --factory --host 127.0.0.1 --port 8765 --reload
```

**macOS / Linux (Bash):**
```bash
cd apps/backend
uv sync
export ORBITO_DEV_MODE=true
uv run alembic upgrade head
uv run uvicorn orbito.main:create_app --factory --host 127.0.0.1 --port 8765 --reload
```

- Health check: `http://127.0.0.1:8765/api/v1/health`
- Interactive OpenAPI docs (Dev Mode only): `http://127.0.0.1:8765/docs`
- Local SQLite data directory defaults to `%APPDATA%\Orbito` on Windows (`~/.local/share/orbito` on Linux/macOS), overridable via `ORBITO_DATA_DIR`.

### 2. Start the Frontend or Desktop App (Tauri 2)

**Option A — Native Desktop Window (Tauri 2, Managed Backend or Dev Backend):**
```powershell
cd apps/desktop
npm install
npm run tauri:dev
```
*(In `tauri:dev`, Tauri connects to `127.0.0.1:8765` if your backend is already running, or automatically spawns a managed FastAPI instance on an ephemeral port with a 256-bit `ORBITO_AUTH_TOKEN`.)*

**Option B — Browser Dev Mode (React + Vite only):**
```powershell
cd apps/desktop
npm install
npm run dev
```

Open **`http://localhost:1420`** in your browser. The Workspace UI connects to `http://127.0.0.1:8765` by default in Browser Dev Mode (configurable via `VITE_API_BASE_URL` and `VITE_ORBITO_AUTH_TOKEN`).

### 3. Run Verification Suites

**Backend (`apps/backend`):**
```powershell
uv run ruff check src tests alembic
uv run mypy src
uv run pytest -v
```

**Frontend & Tauri (`apps/desktop`):**
```powershell
npm run lint
npm run typecheck
npm run test
npm run build
cd src-tauri; cargo test
```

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
│   ├── rules/                               # Antigravity project rules
│   └── skills/                              # Reserved for future project-specific skills
├── .github/
│   └── workflows/
│       └── ci.yml                           # Backend & Frontend CI pipeline
├── apps/
│   ├── backend/                             # Python + FastAPI modular monolith + Alembic + tests
│   └── desktop/                             # React + TypeScript + Vite + Tailwind (+ src-tauri in M3.2)
├── docs/
│   ├── product/                             # Vision & confirmed MVP requirements
│   ├── architecture/
│   │   ├── system-architecture.md           # Hybrid desktop architecture & data flows
│   │   └── decisions/                       # Confirmed ADRs (ADR-0001 to ADR-0005)
│   ├── database/
│   │   └── erd.md                           # Confirmed 11-table MVP schema
│   └── development/
│       └── development-roadmap.md           # Phased implementation roadmap & exit gates
└── README.md
```

---

## Key Documents

- **AI Agent Entry Point**: [`AGENTS.md`](AGENTS.md)
- **Product Vision & Requirements**: [`docs/product/project-overview.md`](docs/product/project-overview.md), [`docs/product/product-requirements.md`](docs/product/product-requirements.md)
- **System Architecture & ADRs**: [`docs/architecture/system-architecture.md`](docs/architecture/system-architecture.md), [`docs/architecture/decisions/README.md`](docs/architecture/decisions/README.md)
- **Confirmed MVP ERD**: [`docs/database/erd.md`](docs/database/erd.md)
- **Development Roadmap**: [`docs/development/development-roadmap.md`](docs/development/development-roadmap.md)
