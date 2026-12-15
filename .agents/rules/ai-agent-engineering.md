---
trigger: model_decision
description: "Apply when designing or implementing LangGraph workflows, Google Gemini API integrations, agent tools, prompts, memory retrieval, risk assessment, approval flows, or action audit logging in Orbito."
---

# Orbito AI Agent Engineering Rules

## 1. Mandatory Execution Boundary

The AI agent must **never** read from or write to SQLite directly, nor import SQLAlchemy sessions/models into graph nodes or prompts.

Every data access or state mutation must traverse:

```text
Agent (LangGraph) → Tools → Application Services → Persistence Layer → SQLite
```

- Tools are thin, typed adapters that validate arguments (via Pydantic) and invoke existing Application Services.
- Business invariants, authorization checks, and transaction handling belong in Application Services—never solely in LLM prompts.

## 2. Explicit Validation, Risk Assessment & User Approval

Treat LLM outputs as untrusted structured proposals until validated:

- **Input Validation**: Every tool invocation must validate schema types, entity references, and domain constraints via Pydantic and Application Services before execution.
- **Risk Classification**: Classify every agent tool by operational impact (e.g., read-only retrieval, low-risk additive/reversible write, high-risk/bulk/destructive mutation). Exact risk policy tiers must be approved before implementation.
- **Human-in-the-Loop Approval**: Operations that modify important user state, delete data, alter schedules/dependencies in bulk, or carry ambiguity must pause for explicit user review and approval (e.g., via LangGraph interrupt/resume patterns) rather than executing silently.
- **No Silent Fallback on Errors**: If a tool call fails validation or service execution, surface the structured error to the graph state and user cleanly; do not fabricate success or silently mutate alternative records.

## 3. LangGraph Orchestration Discipline

- Model agent behavior as explicit, inspectable state graphs (intent understanding → context retrieval → planning/proposal → risk/approval gate → approved execution → progress summary).
- Keep graph state minimal, strongly typed, and serializable so paused/interrupted approval workflows can resume deterministically.
- Bound loops, retries, and tool-call iterations to prevent infinite agent execution or local resource exhaustion.

## 4. Cloud LLM Runtime (Google Gemini API BYOK) Constraints (ADR-0005)

- Call the Google Gemini REST API directly via `httpx` (`LLMClientProtocol` / `GeminiHttpClient`) using native JSON mode (`responseMimeType: "application/json"`), passing the API key strictly via the `x-goog-api-key` HTTP header (never in URL query parameters, logs, or SQLite).
- Prefer narrow, unambiguous tool schemas with explicit enum values (`HierarchyStatus`, `TaskStatus`, `Priority`, `MemoryType`), `YYYY-MM-DD` date formats, and `current_date` injected into retrieved context so relative date requests resolve deterministically.
- Handle missing/invalid API keys (`401`/`403`), rate limits/quota exhaustion (`429`), network offline errors, timeouts, and malformed model output gracefully so the rest of Orbito remains 100% usable offline as a deterministic project management app.
- Disclose clearly in the UI that running the AI Agent transmits relevant conversation, task, and active memory context to Google's Gemini API.

## 5. Context, Memory & Auditability

- Retrieve only relevant project/task/memory context for the current user intent rather than stuffing entire databases into prompts.
- Treat `Memories` as curated, inspectable context—never let the agent silently invent persistent facts without clear provenance or user visibility.
- Record meaningful proposed, approved, rejected, executed, and failed agent actions in `Action Logs` through the Application Service layer so users can audit what the agent did and why.
