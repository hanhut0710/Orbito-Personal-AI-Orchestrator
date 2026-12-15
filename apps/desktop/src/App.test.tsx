import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { OrbitoApiClient, OrbitoApiError } from "./api/client";
import type {
  AgentActionLog,
  Conversation,
  LlmHealth,
  Memory,
  Task,
  UserActionLog,
  UserPreferences,
} from "./api/types";
import { App } from "./App";

const TODAY = "2026-12-13";

const SAMPLE_TASKS: Task[] = [
  {
    id: "t-1",
    project_id: null,
    milestone_id: null,
    title: "Review Phase 3 UI",
    description: null,
    status: "in_progress",
    priority: "high",
    scheduled_date: TODAY,
    due_date: null,
    version: 1,
    archived_at: null,
    created_at: "2026-12-13T01:00:00Z",
    updated_at: "2026-12-13T01:00:00Z",
    is_standalone: true,
    is_blocked_by_dependencies: false,
    blocking_task_ids: [],
  },
];

const SAMPLE_PENDING_MEMORIES: Memory[] = [
  {
    id: "m-1",
    project_id: null,
    source_conversation_id: null,
    content: "Prefer concise task breakdowns",
    memory_type: "preference",
    status: "pending_review",
    archived_at: null,
    created_at: "2026-12-13T01:00:00Z",
    updated_at: "2026-12-13T01:00:00Z",
  },
];

const SAMPLE_LOGS: UserActionLog[] = [
  {
    id: "log-1",
    batch_id: null,
    action_type: "update",
    target_entity_type: "task",
    target_entity_id: "t-1",
    target_title: "Review Phase 3 UI",
    after_version: 2,
    before_state_json: "{}",
    after_state_json: "{}",
    undone_at: null,
    undo_of_log_id: null,
    created_at: "2026-12-13T02:00:00Z",
  },
  {
    id: "log-2",
    batch_id: null,
    action_type: "delete",
    target_entity_type: "task",
    target_entity_id: "t-old",
    target_title: "Deleted Task",
    after_version: null,
    before_state_json: "{}",
    after_state_json: null,
    undone_at: null,
    undo_of_log_id: null,
    created_at: "2026-12-13T01:30:00Z",
  },
];

const SAMPLE_PREFS: UserPreferences = {
  id: 1,
  llm_base_url: "https://generativelanguage.googleapis.com/v1beta",
  llm_model: "gemini-3.5-flash-lite",
  llm_api_key_configured: true,
  llm_api_key_masked: "AIza...7x9Q",
  timezone: "Asia/Ho_Chi_Minh",
  work_day_start: "09:00",
  work_day_end: "18:00",
  default_approval_mode: "always_ask",
  updated_at: "2026-12-14T01:00:00Z",
};

const SAMPLE_CONVERSATIONS: Conversation[] = [
  {
    id: "conv-1",
    goal_id: null,
    project_id: null,
    title: "Daily Planning",
    summary: "Planning Phase 4 tasks.",
    summary_updated_at: "2026-12-13T01:00:00Z",
    archived_at: null,
    created_at: "2026-12-13T01:00:00Z",
    updated_at: "2026-12-13T01:00:00Z",
  },
];

const SAMPLE_AGENT_LOGS: AgentActionLog[] = [
  {
    id: "alog-1",
    conversation_id: "conv-1",
    run_id: "run-1",
    proposal_group_id: "grp-pending",
    tool_name: "create_task",
    action_type: "create",
    risk_level: "tier2",
    approval_status: "awaiting_approval",
    target_entity_type: "task",
    target_entity_id: null,
    target_title: "Keep This Task",
    after_version: null,
    request_payload_json: '{"title":"Keep This Task"}',
    before_state_json: null,
    after_state_json: null,
    error_message: null,
    decided_at: null,
    executed_at: null,
    undone_at: null,
    undo_of_log_id: null,
    created_at: "2026-12-13T02:00:00Z",
  },
  {
    id: "alog-2",
    conversation_id: "conv-1",
    run_id: "run-1",
    proposal_group_id: "grp-pending",
    tool_name: "create_task",
    action_type: "create",
    risk_level: "tier2",
    approval_status: "awaiting_approval",
    target_entity_type: "task",
    target_entity_id: null,
    target_title: "Skip This Task",
    after_version: null,
    request_payload_json: '{"title":"Skip This Task"}',
    before_state_json: null,
    after_state_json: null,
    error_message: null,
    decided_at: null,
    executed_at: null,
    undone_at: null,
    undo_of_log_id: null,
    created_at: "2026-12-13T02:00:01Z",
  },
  {
    id: "alog-exec",
    conversation_id: "conv-1",
    run_id: "run-0",
    proposal_group_id: "grp-done-123",
    tool_name: "create_task",
    action_type: "create",
    risk_level: "tier1",
    approval_status: "executed",
    target_entity_type: "task",
    target_entity_id: "t-99",
    target_title: "Agent Executed Task",
    after_version: 1,
    request_payload_json: '{"title":"Agent Executed Task"}',
    before_state_json: null,
    after_state_json: '{"id":"t-99"}',
    error_message: null,
    decided_at: "2026-12-13T01:05:00Z",
    executed_at: "2026-12-13T01:05:01Z",
    undone_at: null,
    undo_of_log_id: null,
    created_at: "2026-12-13T01:05:00Z",
  },
];

const SAMPLE_LLM_HEALTH: LlmHealth = {
  online: true,
  provider: "gemini",
  base_url: "https://generativelanguage.googleapis.com/v1beta",
  configured_model: "gemini-3.5-flash-lite",
  api_key_configured: true,
  model_available: true,
  available_models: ["gemini-3.5-flash-lite", "gemini-3.5-flash"],
  error: null,
};

function createStubClient(): OrbitoApiClient {
  const client = new OrbitoApiClient("http://127.0.0.1:8765", null);
  vi.spyOn(client, "health").mockResolvedValue({
    status: "ok",
    service: "orbito-backend",
    version: "0.1.0",
  });
  vi.spyOn(client, "listGoals").mockResolvedValue([]);
  vi.spyOn(client, "listProjects").mockResolvedValue([]);
  vi.spyOn(client, "listMilestones").mockResolvedValue([]);
  vi.spyOn(client, "listTasks").mockResolvedValue(SAMPLE_TASKS);
  vi.spyOn(client, "listMemories").mockResolvedValue(SAMPLE_PENDING_MEMORIES);
  vi.spyOn(client, "searchMemories").mockResolvedValue([]);
  vi.spyOn(client, "listConversations").mockResolvedValue(SAMPLE_CONVERSATIONS);
  vi.spyOn(client, "listConversationMessages").mockResolvedValue([]);
  vi.spyOn(client, "listUserActions").mockResolvedValue(SAMPLE_LOGS);
  vi.spyOn(client, "listAgentActions").mockResolvedValue(SAMPLE_AGENT_LOGS);
  vi.spyOn(client, "getPreferences").mockResolvedValue(SAMPLE_PREFS);
  vi.spyOn(client, "getLlmHealth").mockResolvedValue(SAMPLE_LLM_HEALTH);
  vi.spyOn(client, "getAgentRun").mockResolvedValue({
    run_id: "run-1",
    conversation_id: "conv-1",
    status: "awaiting_approval",
    proposal_group_id: "grp-pending",
    assistant_message: "Proposed 2 tasks.",
    proposals: SAMPLE_AGENT_LOGS.slice(0, 2),
    error: null,
  });
  return client;
}

describe("Orbito App Workspace", () => {
  it("opens on Dashboard showing Today tasks and handles archive-blocked confirmation", async () => {
    const client = createStubClient();
    const archiveSpy = vi
      .spyOn(client, "archiveTask")
      .mockRejectedValueOnce(
        new OrbitoApiError("Task blocks unfinished tasks.", 409, "task_blocks_dependents", {
          dependent_tasks: [{ id: "t-2", title: "Ship Desktop Shell", status: "todo" }],
        }),
      )
      .mockResolvedValueOnce({ ...SAMPLE_TASKS[0]!, archived_at: "2026-12-13T03:00:00Z" });

    render(<App injectedClient={client} todayOverride={TODAY} />);

    // Dashboard displays today's task by default
    expect(await screen.findByText("Review Phase 3 UI")).toBeInTheDocument();
    expect(screen.getByText("Backend: online")).toBeInTheDocument();

    // Clicking Archive triggers 409 warning modal showing dependent task
    fireEvent.click(screen.getByRole("button", { name: "Archive Review Phase 3 UI" }));
    expect(await screen.findByText("Task Blocks Unfinished Tasks")).toBeInTheDocument();
    expect(screen.getByText("Ship Desktop Shell")).toBeInTheDocument();

    // Confirming calls archiveTask(id, true)
    fireEvent.click(screen.getByRole("button", { name: "Confirm Archive & Unlink" }));
    await waitFor(() => {
      expect(archiveSpy).toHaveBeenNthCalledWith(2, "t-1", true);
    });
  });

  it("supports Human-in-the-Loop memory approval and Audit Undo views", async () => {
    const client = createStubClient();
    const approveSpy = vi
      .spyOn(client, "approveMemory")
      .mockResolvedValue({ ...SAMPLE_PENDING_MEMORIES[0]!, status: "active" });

    render(<App injectedClient={client} todayOverride={TODAY} />);
    await screen.findByText("Review Phase 3 UI");

    // Switch to Memories tab and approve pending memory
    fireEvent.click(screen.getByRole("button", { name: /Memories/i }));
    expect(await screen.findByText("Prefer concise task breakdowns")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith("m-1");
    });

    // Switch to Audit & Undo tab: reversible update shows Undo, hard delete shows Irreversible
    fireEvent.click(screen.getByRole("button", { name: /Audit & Undo/i }));
    expect(await screen.findByText("Deleted Task")).toBeInTheDocument();
    expect(screen.getByText("Irreversible")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
  });

  it("restores pending Proposal Review Card (G-A), toggles item, and supports Agent Group Undo", async () => {
    const client = createStubClient();
    const decisionSpy = vi.spyOn(client, "submitAgentDecision").mockResolvedValue({
      run_id: "run-1",
      conversation_id: "conv-1",
      status: "completed",
      proposal_group_id: "grp-pending",
      assistant_message: "Done.",
      proposals: [],
      error: null,
    });
    const undoGroupSpy = vi.spyOn(client, "undoAgentProposalGroup").mockResolvedValue({
      undone_log_ids: ["alog-exec"],
      undo_log_ids: ["ulog-1"],
      batch_id: "grp-done-123",
    });

    render(<App injectedClient={client} todayOverride={TODAY} />);
    await screen.findByText("Review Phase 3 UI");

    // Open AI Agent tab -> Proposal Review Card is automatically restored from persisted run
    fireEvent.click(screen.getByRole("button", { name: /AI Agent/i }));
    expect(await screen.findByText("Keep This Task")).toBeInTheDocument();
    expect(screen.getByText("Skip This Task")).toBeInTheDocument();

    // Deselect "Skip This Task" and click Approve Selected (1)
    fireEvent.click(screen.getByRole("button", { name: "Toggle proposal Skip This Task" }));
    fireEvent.click(screen.getByRole("button", { name: "Approve Selected (1)" }));
    await waitFor(() => {
      expect(decisionSpy).toHaveBeenCalledWith("run-1", "approve_selected", ["alog-1"]);
    });

    // Switch to Audit & Undo -> Agent Action Logs -> Undo Group
    fireEvent.click(screen.getByRole("button", { name: /Audit & Undo/i }));
    fireEvent.click(screen.getByRole("button", { name: /Agent Action Logs/i }));
    expect(await screen.findByText("Agent Executed Task")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Undo Group" }));
    await waitFor(() => {
      expect(undoGroupSpy).toHaveBeenCalledWith("grp-done-123");
    });
  });

  it("manages Gemini API key, Test Connection, and Privacy Disclosure in Preferences", async () => {
    const client = createStubClient();
    const setKeySpy = vi.spyOn(client, "setLlmApiKey").mockResolvedValue({
      ...SAMPLE_PREFS,
      llm_api_key_configured: true,
      llm_api_key_masked: "AIza...9999",
      updated_at: "2026-12-14T02:00:00Z",
    });
    const deleteKeySpy = vi.spyOn(client, "deleteLlmApiKey").mockResolvedValue({
      ...SAMPLE_PREFS,
      llm_api_key_configured: false,
      llm_api_key_masked: null,
      updated_at: "2026-12-14T02:05:00Z",
    });

    render(<App injectedClient={client} todayOverride={TODAY} />);
    await screen.findByText("Review Phase 3 UI");

    // Open Preferences tab -> shows masked Windows Credential Manager status and Privacy Disclosure
    fireEvent.click(screen.getByRole("button", { name: /Preferences/i }));
    expect(
      await screen.findByText(/Stored in Windows Credential Manager \(AIza\.\.\.7x9Q\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Privacy Disclosure:/i)).toBeInTheDocument();

    // Gemini Model dropdown is restricted strictly to gemini-3.5-flash-lite and gemini-3.5-flash
    const modelSelect = screen.getByLabelText("Gemini Model") as HTMLSelectElement;
    expect(Array.from(modelSelect.options).map((opt) => opt.value)).toEqual([
      "gemini-3.5-flash-lite",
      "gemini-3.5-flash",
    ]);
    fireEvent.change(modelSelect, { target: { value: "gemini-3.5-flash" } });
    expect(modelSelect).toHaveValue("gemini-3.5-flash");

    // Save a new Gemini API key
    const keyInput = screen.getByLabelText("Gemini API Key");
    fireEvent.change(keyInput, { target: { value: "AIzaSyNewExampleKey9999" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Key/i }));
    await waitFor(() => {
      expect(setKeySpy).toHaveBeenCalledWith("AIzaSyNewExampleKey9999");
    });

    // Remove the stored key
    fireEvent.click(screen.getByRole("button", { name: /Remove Key/i }));
    await waitFor(() => {
      expect(deleteKeySpy).toHaveBeenCalledTimes(1);
    });
  });
});
