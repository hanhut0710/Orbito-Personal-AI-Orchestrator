# Orbito — Phase 5 Implementation Plan (Hardening, UI/UX Polish & Windows Packaging)

> **Document Status**: **Proposed Blueprint — Ready for Coding Conversation**  
> **Date**: 2026-12-15  
> **Grounded In**: [ADR-0001](../architecture/decisions/0001-database-domain-schema-and-undo.md) through [ADR-0005](../architecture/decisions/0005-gemini-api-llm-runtime-and-credential-storage.md) and pre-Phase 5 evaluation results in [`docs/development/agent-eval-gemini-baseline.md`](./agent-eval-gemini-baseline.md).

---

## 1. Executive Summary & Baseline Evidence

Pre-Phase 5 testing on **`gemini-3.5-flash-lite`** and **`gemini-3.5-flash`** (2026-12-15) confirmed that the core architecture is solid:
- **Speed & Reliability**: ~5s per turn (down from `>60s` timeout on local `qwen3:4b`), 0 malformed JSON failures.
- **Safety & Governance**: 100% pass on `D-Block` (no Hard Delete), HITL `propose_memory` (even under `auto_tier1`), Prompt Injection resistance, Windows Credential Manager isolation, Reload Recovery, and Group Undo Version Conflict detection.
- **Concrete Gaps Found During Testing (Driving Phase 5 Scope)**:
  1. **TC-02 (Root Cause Bug)**: `build_fts5_match_query` joins all prompt tokens with spaces (SQLite FTS5 implicit `AND`), so multi-word prompts return `[]` active memories.
  2. **TC-11 (Rate Limit & Token Budget)**: Sequential Gemini runs hit HTTP `429`; `context_json` currently sends verbose/null fields and up to 40 tasks + 30 milestones + 20 projects + 20 goals every turn.
  3. **TC-01 (Real-Time Streaming)**: Non-streaming `:generateContent` makes the chat UI appear frozen for ~5s until the full JSON returns.
  4. **TC-04 (Clarifying Missing Dates)**: Agent should politely clarify or remind about missing `scheduled_date` / `due_date` when timing is ambiguous.
  5. **TC-08, TC-17, UX-06 (Non-IT Vietnamese Logs)**: Technical English strings (`DAG cycle`, `tier2`, `add_dep`, `Executed create_task`, `Running tool: retrieve_context`, `version conflict`) are hard for non-IT users to understand.
  6. **UX-03 (Chat Layout Broken — Must-Fix)**: Long chats stretch the whole page vertically (no internal scroll/auto-scroll); long responses stretch the container horizontally; single-line `<input>` blocks `Shift + Enter`; raw Markdown markers (`**...**`) show unformatted.
  7. **UX-04 (Chat Flow Friction — Must-Fix)**: User's just-sent message disappears until the agent run finishes; conversations lack scope badges (`Global / Project / Goal`); users are forced to manually invent a conversation title before chatting; delete button lacks confirmation.
  8. **UX-05 (Pending Approval Discovery — Must-Fix)**: Conversations with `awaiting_approval` proposals need per-conversation count badges and an app-load Alert banner jumping straight to pending approvals.

---

## 2. Mandatory Guardrails (Carry Into Coding Conversation)

Never violate these confirmed invariants during Phase 5:
- **Local-First SQLite**: `orbito.db` + `agent_checkpoints.db` remain 100% local; manual workspace remains 100% offline-capable.
- **Strict Agent Execution Boundary**: `Agent → Tools → Application Services → Persistence Layer → SQLite` (no direct DB access in LangGraph nodes).
- **Credential Hygiene (ADR-0005)**: Never store raw Gemini API keys in SQLite, `agent_checkpoints.db`, logs, or URL query strings; always use `SecretStoreProtocol` (`keyring`) and `x-goog-api-key` header.
- **Safety Policies (ADR-0004)**: Keep `D-Block` (no Hard Delete tool), Toggle Checklist (`G-A`), HITL `pending_review` for `memories`, and Scoped Reversible Undo intact.
- **Approval Gate**: Pause for human confirmation before adding any new third-party dependency (e.g., a Markdown package if not writing a tiny pure-React renderer, or choosing the Phase 5C Python bundling tool).

---

## 3. Milestone Breakdown

Phase 5 is split into **three sequential, independently verifiable milestones**:
- **Phase 5A**: Backend & AI Agent Hardening (`apps/backend`)
- **Phase 5B**: UI/UX Polish & Non-IT Vietnamese Experience (`apps/desktop`)
- **Phase 5C**: Windows Desktop Packaging & Release Verification (`apps/desktop/src-tauri` + build pipeline)

---

### Milestone 5A: Backend & AI Agent Hardening

#### 5A.1 — Fix SQLite FTS5 Memory Retrieval (`TC-02`)
- **Problem**: `apps/backend/src/orbito/modules/memories/repository.py` (`build_fts5_match_query`, lines 16–21) returns `" ".join(f'"{token}"' for token in tokens)`, which SQLite FTS5 evaluates as **`AND`** across every word in the user's prompt.
- **Files to edit**:
  - `apps/backend/src/orbito/modules/memories/repository.py`
  - `apps/backend/src/orbito/modules/memories/service.py`
  - `apps/backend/src/orbito/modules/agent/graph.py`
  - `apps/backend/tests/test_memories_api.py`
  - `apps/backend/tests/test_agent_runtime.py`
- **Implementation steps**:
  1. Update `build_fts5_match_query` to support `OR` matching (`" OR ".join(...)`) ranked by `bm25(memories_fts)` (filtering out very short/duplicate tokens and capping token count e.g. 24 to prevent huge FTS expressions). Keep strict `AND` available only if explicitly requested for exact UI search, or use `OR` + `bm25` consistently.
  2. In `retrieve_context` (`graph.py`), combine:
     - Top FTS5 matches for `state["prompt"]` (scoped to `conv.project_id` + global `NULL`), **plus**
     - Top active `preference` and `constraint` memories in scope (ordered by `updated_at DESC`, e.g., up to 5) merged & deduplicated by `id` (total capped at `limit=10`).
     - *Why*: User scheduling preferences (e.g., *"deep work 20h–23h"*) remain visible to the agent even when the user's question uses synonyms or different phrasing.
  3. Add regression tests in `test_memories_api.py` verifying a 15-word Vietnamese prompt matches an active memory containing only 2 overlapping words, and verifying `pending_review`/`rejected` memories are still strictly excluded.

#### 5A.2 — Context Token Compaction & Rate-Limit (`429`) Resilience (`TC-11`)
- **Files to edit**:
  - `apps/backend/src/orbito/modules/agent/graph.py`
  - `apps/backend/src/orbito/modules/agent/llm_client.py`
  - `apps/backend/tests/test_agent_runtime.py`
- **Implementation steps**:
  1. **Compact `context_json` in `retrieve_context`**:
     - Omit keys whose value is `None` or empty lists (`blocking_task_ids: []`, `due_date: null`, etc.).
     - Serialize with compact separators `json.dumps(context_payload, ensure_ascii=False, separators=(",", ":"))`.
     - Prioritize active tasks (`todo`, `in_progress`, `blocked`) first and cap completed (`done`/`cancelled`) tasks in context (e.g., latest 5) so token count stays lean as the workspace grows.
     - Trim `recent_messages` to the latest 8–10 messages (or truncate very long historical execution summaries).
  2. **Graceful `429` Auto-Retry in `GeminiHttpClient.chat_json` (and streaming variant)**:
     - When Google Gemini API returns HTTP `429`, retry up to **2 times** with bounded backoff (honor `Retry-After` header if numeric and `<= 10s`, otherwise `1.5s`, then `3.5s`), properly propagating `asyncio.CancelledError` if the user clicks **Stop**.
     - Emit an SSE `status_changed` event (e.g. `{"status": "retrying", "stage": "rate_limit_backoff", "attempt": 1}`) so the UI informs the user instead of hanging silently.
     - After retries exhaust, raise `LLMUnavailableError` with `code="llm_rate_limited"` and a clear non-technical message explaining how long to wait.
  3. Add unit tests simulating `429 → 200` (succeeds after retry) and `429 → 429 → 429` (returns structured `llm_rate_limited` error without leaking key).

#### 5A.3 — Real-Time Streaming of `assistant_message` (`TC-01`)
- **Design**: Preserve `responseMimeType: "application/json"` and strict Pydantic validation while eliminating the 5-second blank screen!
- **Files to edit**:
  - `apps/backend/src/orbito/modules/agent/llm_client.py`
  - `apps/backend/src/orbito/modules/agent/graph.py`
  - `apps/backend/tests/test_agent_runtime.py`
- **Implementation steps**:
  1. Add a streaming method (or optional callback `on_text_delta: Callable[[str], None] | None = None` on `chat_json`) in `GeminiHttpClient` calling `POST {base_url}/models/{model}:streamGenerateContent?alt=sse` with the same `x-goog-api-key` header and `generationConfig`.
  2. Skip any candidate part with `thought: true` in each SSE chunk, concatenate final text parts, and feed chunks into a small deterministic **incremental JSON string extractor** targeting the `"assistant_message"` field (the first key in `SYSTEM_PROMPT`'s JSON schema):
     - As unescaped characters of `"assistant_message"` arrive, emit `token_delta` SSE events to the frontend in real time!
     - Once the stream completes, pass the full accumulated JSON text into `_parse_plan_output(raw)` as before so proposal validation, `D-Block`, and `agent_action_logs` remain 100% deterministic.
  3. Keep `LLMClientProtocol` backward-compatible so existing test doubles work seamlessly, and add unit tests for incremental JSON string extraction (including escaped quotes `\"`, newlines `\n`, Unicode Vietnamese characters, and split chunks).

#### 5A.4 — Prompt Tuning for Missing Dates & Auto-Title (`TC-04`, `UX-04`)
- **Files to edit**:
  - `apps/backend/src/orbito/modules/agent/schemas.py`
  - `apps/backend/src/orbito/modules/agent/graph.py`
  - `apps/backend/src/orbito/modules/conversations/schemas.py`
  - `apps/backend/tests/test_agent_runtime.py`
- **Implementation steps**:
  1. **Missing Dates / Deadlines (`TC-04`)**:
     - Update `SYSTEM_PROMPT` so when the user asks to create a task/milestone without mentioning a date/deadline:
       - If the user clearly requests creating the task right away, propose `create_task` with `scheduled_date: null`, `due_date: null` **and** explicitly ask in `assistant_message` whether they want to set a target date or deadline.
       - If the prompt itself expresses uncertainty about scheduling (e.g., *"sắp xếp giúp tôi làm việc X vào lúc rảnh"*), return `"proposals": []` and ask for their preferred date/deadline first.
  2. **Automatic Conversation Title (`UX-04`)**:
     - Add optional `conversation_title: str | None = None` to `AgentPlanOutput` and document in `SYSTEM_PROMPT`: *"Only populate `conversation_title` (3–7 words in the user's language) when the current conversation title is empty or a default placeholder like 'Hội thoại mới' / 'New Conversation'."*
     - In `ConversationCreate`, allow optional `title` defaulting to `"Hội thoại mới"` (still enforcing non-empty trimmed string).
     - In `finalize` (`graph.py`), if `conversation.title` is still the placeholder (`"Hội thoại mới"` / `"New Conversation"`): update it via `ConversationsService.update_conversation(...)` using `plan.conversation_title`, falling back deterministically to the cleaned first ~48 chars of the first user prompt if omitted.

#### 5A.5 — Non-IT Vietnamese Error & Execution Summary Messages (`TC-08`, `TC-17`, `UX-06`)
- **Files to edit**:
  - `apps/backend/src/orbito/modules/agent/graph.py`
  - `apps/backend/src/orbito/modules/agent/llm_client.py`
  - `apps/backend/src/orbito/modules/planning/service.py` *(keep error `code` unchanged!)*
- **Implementation steps**:
  - Keep all HTTP status codes and machine-readable `OrbitoError.code` values (`cycle_detected`, `archive_blocked`, `undo_version_conflict`, `llm_not_configured`, `llm_auth_error`, `llm_rate_limited`, `llm_network_error`, etc.) **unchanged** so tests and frontend mappings remain deterministic.
  - Format `finalize` execution summaries cleanly in natural Vietnamese (or matching language) without exposing raw function names like `Executed add_task_dependency` or raw tracebacks (e.g., *"Đã tạo công việc: ..."*, *"Đã từ chối đề xuất: ..."*, *"Không thể thực hiện: hai công việc không thể phụ thuộc vòng tròn lẫn nhau"*).

---

### Milestone 5B: UI / UX Polish & Non-IT Experience (`apps/desktop`)

#### 5B.1 — Fix Chat Layout Overflow, Auto-Scroll, Markdown & `Shift+Enter` (`UX-03` — Must-Fix)
- **Files to edit**:
  - `apps/desktop/src/components/AgentView.tsx`
  - `apps/desktop/src/App.tsx`
  - *(New)* `apps/desktop/src/components/MarkdownMessage.tsx` (lightweight safe pure-React renderer — zero new dependencies, no `dangerouslySetInnerHTML`)
- **Implementation steps**:
  1. **Vertical Lock & Internal Scroll**: Constrain the `AgentView` grid to viewport height (`h-[calc(100vh-8.5rem)] min-h-[520px]`), making both the left conversations list and the right messages timeline scroll independently (`overflow-y-auto min-h-0`).
  2. **Auto-Scroll**: Attach a bottom sentinel `ref` in the messages list and auto-scroll smoothly whenever `messages.length`, `streamedText`, or `pendingProposals.length` changes (respecting if the user manually scrolled up).
  3. **Fix Horizontal Stretching**: Apply `min-w-0` on all flex/grid columns (`lg:col-span-4`, `lg:col-span-8`, message containers) and `break-words [overflow-wrap:anywhere] overflow-x-hidden` on message bubbles; keep `<pre>` blocks strictly `max-w-full overflow-x-auto`.
  4. **Multi-line `<textarea>` Input**: Replace `<input type="text">` with an auto-growing `<textarea rows={1}>` (`max-h-36 overflow-y-auto`):
     - `Enter` (without `Shift`, and not during IME composition `!e.nativeEvent.isComposing`) sends the prompt.
     - `Shift + Enter` inserts a newline cleanly.
     - When `pendingProposals.length > 0`, show a clear gentle reminder above the input (or disable sending new prompts until the pending Proposal Review Card is approved/rejected so runs don't interleave confusingly).
  5. **Basic Safe Markdown Renderer**: Render `**bold**`, `*italic*`, `` `inline code` ``, headings, and bullet/numbered lists in assistant messages cleanly so Gemini's responses look polished instead of showing raw asterisks.

#### 5B.2 — Optimistic User Message Display on Send (`UX-04` — Must-Fix)
- **Files to edit**:
  - `apps/desktop/src/components/AgentView.tsx`
- **Implementation steps**:
  - Immediately append an optimistic user message (`id: "optimistic-" + Date.now()`, `role: "user"`, `content: textToSend`) into `messages` state in `handleSendPrompt` before awaiting `startAgentRun`.
  - Keep it visible throughout streaming and replace cleanly when `listConversationMessages(selectedConvId)` returns on completion (or keep/show inline retry indicator if `startAgentRun` fails before persistence).

#### 5B.3 — Zero-Friction Conversation Creation, Scope Badges & Delete Confirmation (`UX-04` — Must-Fix)
- **Files to edit**:
  - `apps/desktop/src/components/AgentView.tsx`
  - `apps/desktop/src/api/types.ts` (make `title?: string` optional on `ConversationCreate`)
- **Implementation steps**:
  1. **No Manual Title Required**: Simplify the "New Conversation" bar to a scope selector (`Toàn cục` / `Dự án` / `Mục tiêu` + entity picker) and a single **"+ Hội thoại mới"** button (title optional; auto-titled from the first prompt per 5A.4).
  2. **Scope Badges**: Show a crisp badge on every conversation row and in the active chat header:
     - `Toàn cục` (slate badge)
     - `Dự án: <Project Title>` (indigo badge)
     - `Mục tiêu: <Goal Title>` (emerald badge)
  3. **Delete Confirmation**: Clicking the trash icon asks for confirmation (inline *"Xóa? [Xác nhận] [Hủy]"* or lightweight modal) before calling `deleteConversation`.

#### 5B.4 — Pending Approval Alerts & Per-Conversation Badges (`UX-05` — Must-Fix)
- **Files to edit**:
  - `apps/desktop/src/App.tsx`
  - `apps/desktop/src/components/AgentView.tsx`
- **Implementation steps**:
  1. Compute `pendingApprovalsByConv: Record<string, number>` and `totalPendingApprovals` from `agentLogs` (`approval_status === "awaiting_approval"`).
  2. **Sidebar Badges**: Show numeric badges on navigation items:
     - `AI Agent` → amber badge when `totalPendingApprovals > 0`.
     - `Memories` → indigo/amber badge when `pendingMemories.length > 0`.
  3. **Per-Conversation Badge**: Inside `AgentView` left sidebar, show an amber pill (e.g., `2 chờ duyệt`) on every conversation with pending proposals.
  4. **App-Load / Global Pending Approval Alert**: In `App.tsx`, whenever `totalPendingApprovals > 0` (including immediately after F5 reload or restarting Orbito), render a prominent dismissible amber alert bar at the top:
     - *"Bạn có X đề xuất từ AI đang chờ duyệt trong hội thoại '<Tên hội thoại>'."* + button **"Xem & duyệt ngay"** that switches to `activeNav = "agent"` and selects that exact `conversation_id` (via lifted `selectedConvId` or initial prop).

#### 5B.5 — Non-IT Vietnamese Labels Across Agent, Status & Audit/Undo (`UX-06`, `TC-08`, `TC-17`)
- **Files to edit**:
  - *(New)* `apps/desktop/src/utils/friendlyLabels.ts`
  - `apps/desktop/src/components/AgentView.tsx`
  - `apps/desktop/src/components/AuditUndoView.tsx`
  - `apps/desktop/src/App.tsx`
- **Implementation steps**:
  1. Create a centralized `friendlyLabels.ts` mapping:
     - Tool & action names → plain Vietnamese (`create_task` → *"Tạo công việc"*, `update_task` → *"Cập nhật công việc"*, `archive_task` → *"Lưu trữ công việc"*, `add_task_dependency` → *"Thêm phụ thuộc công việc"*, `propose_memory` → *"Đề xuất ghi nhớ"*, etc.).
     - Risk levels → plain Vietnamese (`tier1` → *"Thay đổi nhẹ"*, `tier2` → *"Thay đổi quan trọng"*).
     - Approval statuses → plain Vietnamese (`awaiting_approval` → *"Chờ duyệt"*, `executed` → *"Đã thực hiện"*, `rejected` → *"Đã từ chối"*, `failed` → *"Không thành công"*).
     - Live streaming stages (`retrieve_context` → *"Đang đọc dữ liệu công việc..."*, `plan_and_propose` → *"AI đang suy nghĩ và lập đề xuất..."*, `rate_limit_backoff` → *"Đang tạm chờ giới hạn API, tự động thử lại..."*, `approval_required` → *"Đang chờ bạn duyệt đề xuất..."*).
     - Error codes (`cycle_detected`, `archive_blocked`, `undo_version_conflict`, `llm_network_error`, `llm_rate_limited`, `llm_auth_error`) → plain non-IT Vietnamese explanations.
  2. **AuditUndoView Grouping**: Visually group `Agent Action Logs` sharing the same `proposal_group_id` into cards so the **"Hoàn tác cả nhóm"** button clearly maps to which actions will be reverted.
  3. **Avoid Duplicate Error Display**: When an LLM error is already persisted as an assistant message in the chat timeline, avoid echoing the exact same raw error string in a second red alert box unless it's a transport failure before message creation.
  4. **Proposal Review Card (`UX-02`)**: Keep the current clear checklist layout (rated `TỐT`), adding friendly Vietnamese action titles while retaining the payload preview.

---

### Milestone 5C: Windows Desktop Packaging & Release Verification

> **Human Approval Gate (Required Before Coding 5C — per `AGENTS.md` & `ADR-0003`)**:  
> Confirm the Python backend bundling strategy before implementing 5C:
> - **Option 1 (Recommended)**: **PyInstaller `onedir` sidecar (`orbito-backend.exe`)** bundled inside Tauri `resources`, with a dedicated `run_backend.py` entrypoint that runs Alembic migrations programmatically (`alembic.command.upgrade`) and launches `uvicorn` in-process. Clean single executable to spawn from `backend.rs`, fast startup (`onedir` avoids `onefile` extraction latency & antivirus false positives), no Python interpreter needed on user machines.
> - **Option 2**: **Bundled `python-build-standalone` + prebuilt `.venv`** inside Tauri `resources`. Reuses existing `backend.rs` CLI args (`-m alembic`, `-m uvicorn`), but larger bundle size and more files to ship in the installer.

#### 5C.1 — Backend Sidecar Entrypoint & Tauri `backend.rs` Integration
- **Files to create / edit**:
  - *(New)* `apps/backend/src/orbito/sidecar.py` (or `run_backend.py`) — runs Alembic `upgrade head` against `ORBITO_DATA_DIR/orbito.db` (resolving bundled `alembic/` path cleanly under both dev and frozen PyInstaller `_MEIPASS`), then boots `uvicorn.run(create_app(...))`.
  - *(New)* `apps/backend/orbito-backend.spec` (if Option 1 approved) — includes `alembic/`, `alembic.ini`, `tzdata`, `keyring.backends.Windows` hidden imports, `aiosqlite`, `langgraph`, `sqlalchemy`.
  - `apps/desktop/src-tauri/src/backend.rs` — detect bundled sidecar binary in Tauri `resource_dir()` for Release/Managed Mode while preserving Dev Mode (`127.0.0.1:8765` / `ORBITO_EXTERNAL_BACKEND=1`) and existing `ORBITO_PORT`, `ORBITO_AUTH_TOKEN`, `ORBITO_DATA_DIR`, `ORBITO_PARENT_PID`, `CREATE_NO_WINDOW`, and `/internal/shutdown` logic.
  - `apps/desktop/src-tauri/tauri.conf.json` — wire `bundle.resources`, Windows installer targets (`nsis` / `msi`), app metadata, and tightened release CSP allowing only `http://127.0.0.1:*`.

#### 5C.2 — Reproducible Windows Build Script & CI Check
- **Files to create / edit**:
  - *(New)* `scripts/build-windows.ps1` — builds backend sidecar → copies into Tauri resources staging directory → runs `npm run tauri build` → outputs installer artifacts.
  - `.github/workflows/ci.yml` — keep PR lint/test checks fast; optionally add Windows packaging verification job or manual workflow dispatch.

#### 5C.3 — Windows Installer & End-to-End QA Checklist
1. **Clean Environment Test**: Install generated `.exe`/`.msi` on a Windows environment without Python/Node in `PATH`.
2. **Startup & Auto-Migration**: Launch app → verify `ORBITO_DATA_DIR` creates `orbito.db` (migrated to `0002`) and `agent_checkpoints.db` automatically.
3. **Keyring & Gemini Live Check**: Save Gemini API key in Preferences → verify entry in Windows Credential Manager → run streaming prompt + approve proposal → verify instant sync to Dashboard/Hierarchy.
4. **Offline Mode Check**: Disconnect Wi-Fi → verify manual CRUD + Undo works 100% offline and Agent displays friendly Vietnamese network error.
5. **Zombie Process Check**:
   - Close Orbito normally → confirm **0 remaining `orbito-backend.exe` processes** in Task Manager within 2 seconds.
   - Force-kill `Orbito.exe` via Task Manager → confirm parent-PID watchdog in FastAPI terminates `orbito-backend.exe` cleanly within seconds.

---

## 4. Verification Matrix & Exit Criteria

Each milestone must pass all checks before advancing:

| Milestone | Automated Verification Commands | Manual / Evaluation Gate |
|---|---|---|
| **5A (Backend Hardening)** | `uv run pytest`, `uv run ruff check .`, `uv run mypy src` (strict) | Re-test **TC-01** (streaming), **TC-02** (FTS5 `OR` + active preference memory returns `20h–23h`), **TC-04** (date clarification), **TC-08** (Vietnamese logs), **TC-11** (`429` retry/handling) |
| **5B (UI/UX Polish)** | `npm test` (vitest), `npm run lint`, `npx tsc --noEmit`, `npm run build` | Re-test **UX-03** (vertical/horizontal scroll, `Shift+Enter`, Markdown), **UX-04** (optimistic send, auto-title, scope badges, delete confirm), **UX-05** (approval badges + reload alert), **UX-06** (Non-IT Vietnamese Audit/Undo) |
| **5C (Windows Packaging)** | `cargo test` (`src-tauri`), `scripts/build-windows.ps1`, full backend + frontend suite | Clean Windows installer run, Credential Manager roundtrip, offline check, zero zombie backend processes on normal exit & force-kill |

---

## 5. Handoff Prompt Suggestion for Next Coding Conversation

When starting the coding conversation, you can kick off directly with:

> *"Hãy triển khai **Phase 5A và Phase 5B** theo kế hoạch chi tiết trong `docs/development/phase-5-implementation-plan.md`, giữ nguyên toàn bộ ràng buộc của `AGENTS.md` và `ADR-0001`..`ADR-0005`. Chạy đầy đủ kiểm thử sau từng milestone rồi dừng lại hỏi xác nhận phương án đóng gói Python trước khi làm Phase 5C."*
