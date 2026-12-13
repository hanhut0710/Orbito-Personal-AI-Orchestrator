import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { OrbitoApiClient, OrbitoApiError } from "./api/client";
import type { Memory, Task, UserActionLog, UserPreferences } from "./api/types";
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
  ollama_base_url: "http://127.0.0.1:11434",
  ollama_model: "qwen2.5:7b",
  timezone: "Asia/Ho_Chi_Minh",
  work_day_start: "09:00",
  work_day_end: "18:00",
  default_approval_mode: "always_ask",
  updated_at: "2026-12-13T01:00:00Z",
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
  vi.spyOn(client, "listUserActions").mockResolvedValue(SAMPLE_LOGS);
  vi.spyOn(client, "getPreferences").mockResolvedValue(SAMPLE_PREFS);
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
});
