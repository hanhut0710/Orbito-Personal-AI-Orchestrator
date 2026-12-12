# ADR-0003: Tauri 2 to FastAPI Lifecycle, Port Allocation, and Local IPC Security

- **Status**: Confirmed
- **Date**: 2026-12-12
- **Decision Makers**: Project Owner (User) & Architecture Review

## Context

In Orbito's hybrid desktop architecture, Tauri 2 hosts the React UI and manages the local Python FastAPI backend process. Without an explicit startup and security contract, local desktop backends frequently suffer from port collisions, zombie Python processes locking SQLite on Windows, unauthorized local loopback access, and painful packaging refactors later.

## Options Considered

1. **Port & Local IPC Auth**:
   - *Fixed port without session auth*: simpler initial boilerplate, but vulnerable to port conflicts on user machines and unauthorized requests from other local processes or browser tabs.
   - *Dev Mode vs. Managed Runtime Mode with Ephemeral Port & Ephemeral Session Token (Chosen)*: fast developer hot-reload in dev, zero port collision and strong local IPC protection in managed/production runs.
2. **Python Packaging Timing**:
   - *Bundle PyInstaller/Nuitka sidecar starting in Phase 3*: slows down Phase 3–4 iteration heavily due to repeated rebuilds and dynamic-import debugging.
   - *Define OS-standard Startup Contract now; run via local venv in Phase 2–4 and defer distribution packaging to Phase 5 (Chosen)*.

## Decision

1. **Two Operating Modes Under One Startup Contract**:
   - **Dev Mode**: Tauri may connect to an externally started FastAPI server (`uvicorn --reload` on a dev loopback port such as `127.0.0.1:8765`) for rapid iteration and debugging.
   - **Managed / Production Mode**: On launch, Tauri selects an available **ephemeral port** on `127.0.0.1`, generates a **256-bit random per-launch session token**, and spawns FastAPI with environment variables:
     - `ORBITO_HOST=127.0.0.1`
     - `ORBITO_PORT=<ephemeral_port>`
     - `ORBITO_AUTH_TOKEN=<session_token>`
     - `ORBITO_DATA_DIR=<os_app_data_dir>`
2. **Health Check & Frontend Bootstrap**:
   - Tauri polls `GET /api/v1/health` (minimal readiness response, no sensitive data) until the backend is ready.
   - React obtains `{ baseUrl, token }` exclusively through a Tauri IPC command and attaches the token header (`Authorization: Bearer <token>` or `X-Orbito-Token`) to every REST and SSE request.
   - FastAPI binds strictly to `127.0.0.1` and locks CORS strictly to the Tauri WebView origin (plus Vite dev origin in Dev Mode only).
3. **Data Directory Discipline**:
   - Both `orbito.db` and `agent_checkpoints.db` live inside `ORBITO_DATA_DIR` (OS-standard AppData folder provided by Tauri in runtime, overridable to temporary directories in dev/tests).
4. **Windows-First Target & Graceful Shutdown**:
   - **Windows** is the primary development and verification target OS first.
   - Because Windows lacks standard POSIX `SIGTERM` semantics for console child processes, Tauri performs graceful shutdown via an authenticated internal endpoint (e.g., `POST /internal/shutdown` requiring `ORBITO_AUTH_TOKEN`), backed by a parent-PID watchdog / Windows Job Object so backend processes never survive as zombies locking SQLite.
5. **Deferred Distribution Packaging**:
   - Phase 2–4 run the backend through a local Python virtual environment. Distribution packaging (bundled standalone Python runtime or PyInstaller `onedir` sidecar—avoiding `onefile` extraction latency and AV false positives) is deferred to Phase 5 without changing React or FastAPI business code.

## Consequences

- **Positive**: Eliminates port collisions and zombie SQLite locks on Windows; protects local destructive/agent endpoints from unauthorized local access; keeps Phase 2–4 development fast while maintaining a production-ready contract.
- **Negative / Trade-offs**: Adds a lightweight token-verification middleware in FastAPI, a Tauri IPC config command in React, and an authenticated shutdown/watchdog mechanism; distribution bundle size and Windows installer behavior will only be validated in Phase 5.
- **Follow-up Actions**: Document the Startup Contract in `docs/architecture/system-architecture.md` and implement the auth middleware + health/shutdown endpoints in Phase 2/3.
