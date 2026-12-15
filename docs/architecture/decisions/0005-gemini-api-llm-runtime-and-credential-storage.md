# ADR-0005: Google Gemini API LLM Runtime (BYOK) and Windows Credential Manager Storage

- **Status**: Confirmed *(Implemented in Phase 4.5)*
- **Date**: 2026-12-14
- **Decision Makers**: Project Owner (User) & Architecture Review
- **Amends**: Foundational LLM stack decision (Phase 0), `user_preferences` LLM columns in [ADR-0001](./0001-database-domain-schema-and-undo.md), and LLM runtime transport references in [ADR-0004](./0004-agent-runtime-protocol-risk-and-memory-retrieval.md)

## Context

Orbito originally selected **Ollama** for local LLM inference (Phase 0–4). During pre-Phase 5 baseline testing on target Windows consumer hardware (**RTX/GTX 2050 with 4GB VRAM**), 7B models could not run practically, and even stepping down to **`qwen3:4b`** caused severe latency (`>60s` for a simple `"hello"` prompt and immediate timeout on TC-01) due to 4GB VRAM pressure (OS + WebView2 + model weights + KV cache offloading to CPU) and thinking-token overhead.

Even with aggressive tuning of 3B–4B local models, structured JSON tool-calling, bilingual Vietnamese/English planning, ID grounding, and multi-step execution quality remain far below the reliability required for a daily Personal Project Execution Agent.

We needed to decide:
1. Whether to keep Ollama, adopt a hybrid provider layer, or migrate cleanly to a Cloud LLM API.
2. Which LLM provider and HTTP integration approach to adopt.
3. How to store the user's API key (BYOK — Bring Your Own Key) securely on Windows without leaking secrets into `orbito.db` or logs.

## Options Considered

1. **Option A — Hybrid Pluggable Provider (OpenAI-Compatible Cloud API + Keep Local Ollama)**:
   - *Pros*: Retains offline local inference for high-VRAM machines while enabling fast cloud inference.
   - *Cons*: Extra UI/configuration surface and ongoing maintenance for two adapters when the primary target environment cannot run local models reliably.
2. **Option B — Migrate Exclusively to Cloud LLM API (Google Gemini API, BYOK) *(Chosen)***:
   - *Pros*: Fast latency (typically 1–3s), dramatically higher structured JSON and bilingual Vietnamese/English planning quality, free tier available via Google AI Studio, simpler single-provider backend and UI, and zero extra heavyweight SDK when calling Gemini REST API directly via `httpx`.
   - *Cons*: AI Agent execution requires internet connectivity and a user-supplied Gemini API key; relevant task/memory/conversation context is sent to Google Gemini API during agent runs.
3. **Option C — Stay on Local Ollama (3B–4B models with `think: false` and reduced `num_ctx`)**:
   - *Pros*: Fully offline and zero API cost.
   - *Cons*: Unacceptable reasoning and tool-calling ceiling for multi-step personal project planning on 4GB VRAM laptops.

## Decision

1. **Preserve Local-First Primary Storage & All Agent Safety Invariants**:
   - **SQLite (`orbito.db` + `agent_checkpoints.db`) remains 100% local-first.** No cloud database, no cloud sync, no cloud backup, and no Cloud Identity infrastructure (Option A remains unchanged).
   - **Offline Deterministic Workspace**: All non-AI workflows (`Goals`, `Projects`, `Milestones`, `Tasks`, `Dependencies`, `Memories`, `Audit`, `Undo`, `Preferences`) continue to operate **100% offline** when internet access is absent or no Gemini API key is configured.
   - **Unchanged Agent Boundaries**: `Agent → Tools → Application Services → Persistence Layer → orbito.db`, 4-tier Risk Matrix, `D-Block` (no Hard Delete), Toggle Checklist (`G-A`), `M-FTS` (SQLite FTS5), and REST + SSE (`run_id`) remain unchanged.

2. **Replace Ollama with Google Gemini API (BYOK) via `httpx`**:
   - Remove the local Ollama runtime adapter (`ollama_client.py`) and replace it with `modules/agent/llm_client.py` (`LLMClientProtocol`, `LLMUnavailableError`, `GeminiHttpClient`).
   - Call Google Gemini REST API directly using the existing `httpx` dependency (no heavyweight third-party LLM SDK required):
     - Default base URL: `https://generativelanguage.googleapis.com/v1beta`
     - Default model: `gemini-3.5-flash-lite` (user-configurable in Preferences via live model selector fetched from `GET {base_url}/models`).
     - Health check: `GET {base_url}/models/{model}` with `x-goog-api-key` header.
     - Structured JSON generation: `POST {base_url}/models/{model}:generateContent` with `systemInstruction`, `contents`, and `generationConfig: { responseMimeType: "application/json", temperature: 0.2 }`.
   - **Security rule for HTTP transport**: Always pass the Gemini API key in the **`x-goog-api-key` HTTP header** — never in URL query parameters (`?key=...`) so it cannot leak into HTTP client logs, tracebacks, or error strings.
   - Replace `/api/v1/agent/ollama/health` with **`GET /api/v1/agent/llm/health`**.

3. **Store Gemini API Key in Windows Credential Manager (`keyring`)**:
   - Add lightweight backend dependencies: **`keyring`** (`>=25.0.0,<26.0.0`) for Windows Credential Manager storage and **`tzdata`** (`>=2024.2`) so Python `zoneinfo.ZoneInfo` resolves IANA timezones reliably on Windows.
   - Introduce `shared/secrets.py` with `SecretStoreProtocol` and `KeyringSecretStore` storing the credential under service name **`Orbito`** and account **`gemini_api_key`** (allowing deterministic in-memory fakes in `pytest` and CI without touching the host OS keychain).
   - **Never store the API key in SQLite (`orbito.db`)**, never write it to logs or `agent_action_logs`, and never return the raw key in any REST response.
   - Expose authenticated secret management endpoints on `preferences`:
     - `GET /api/v1/preferences` returns `llm_api_key_configured: bool` and `llm_api_key_masked: str | None` (e.g., `AIza...7x9Q`).
     - `PUT /api/v1/preferences/llm-api-key` saves/updates the key in Windows Credential Manager.
     - `DELETE /api/v1/preferences/llm-api-key` removes the key from Windows Credential Manager.

4. **Database Schema Migration (`user_preferences`)**:
   - Add Alembic migration `0002_replace_ollama_with_llm_preferences.py` using SQLite-safe `batch_alter_table`:
     - Rename/replace `ollama_base_url` → `llm_base_url` (default `https://generativelanguage.googleapis.com/v1beta`).
     - Rename/replace `ollama_model` → `llm_model` (default `gemini-3.5-flash-lite`).
     - Migrate any existing singleton `id = 1` row from local Ollama defaults to Gemini defaults cleanly and support reversible `downgrade`.

5. **Prompt & Context Hardening (Alongside Migration)**:
   - Inject `current_date` (`YYYY-MM-DD`, computed using `user_preferences.timezone`) into `retrieve_context` so relative date prompts (*"hôm nay"*, *"ngày mai"*, *"tuần sau"*) resolve deterministically.
   - Document exact valid enums (`HierarchyStatus`, `TaskStatus`, `Priority`, `MemoryType`) and `YYYY-MM-DD` date format explicitly in `SYSTEM_PROMPT`.

6. **Privacy Transparency**:
   - Preferences and Agent views must clearly disclose that enabling/running the AI Agent transmits relevant conversation messages, task context, and active memories to Google's Gemini API using the user's own API key.

## Consequences

- **Positive**:
  - Eliminates 4GB VRAM hardware bottlenecks and 60s+ timeouts on Windows consumer laptops.
  - Substantially improves structured JSON adherence, Vietnamese/English understanding, and multi-step planning accuracy.
  - Keeps SQLite local-first ownership intact while protecting user API keys via OS-native Windows Credential Manager.
  - Minimizes dependency bloat (only `keyring` added; reuses existing `httpx`).
- **Negative / Trade-offs**:
  - AI Agent features require internet connectivity, a valid Google Gemini API key, and respect Google API rate limits/quotas (`429` handling required).
  - Relevant personal project context leaves the local machine to Google Gemini API during agent runs (disclosed in UI; manual workspace stays 100% local/offline).
  - Drops local Ollama runtime support from the MVP codebase (can be re-introduced later behind `LLMClientProtocol` if ever needed).
- **Follow-up Actions**:
  - **Docs & Rules (Current Step)**: Update `AGENTS.md`, `.agents/rules/*.md`, `docs/architecture/`, `docs/database/erd.md`, `docs/product/`, `docs/development/development-roadmap.md`, and the Phase 5 evaluation checklist.
  - **Code Implementation (Next Coding Conversation)**: Implement Alembic migration `0002`, `shared/secrets.py`, `modules/agent/llm_client.py`, `preferences` API/UI key management, `AgentView` status bar, prompt/context updates, and full backend + frontend test verification before running Phase 5 Gemini evaluation.
