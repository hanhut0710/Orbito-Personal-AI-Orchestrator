/**
 * Typed REST client for the local Orbito FastAPI modular monolith.
 */

import type {
  AgentActionLog,
  AgentDecisionKind,
  AgentRunStart,
  AgentRunState,
  AgentSseEvent,
  ApiErrorBody,
  Conversation,
  ConversationCreate,
  ConversationMessage,
  Goal,
  GoalCreate,
  GoalUpdate,
  HealthResponse,
  LlmHealth,
  Memory,
  MemoryCreate,
  Milestone,
  MilestoneCreate,
  MilestoneUpdate,
  ProgressSummary,
  Project,
  ProjectCreate,
  ProjectUpdate,
  Task,
  TaskCreate,
  TaskDependency,
  TaskUpdate,
  UndoResult,
  UserActionLog,
  UserPreferences,
  UserPreferencesUpdate,
} from "./types";

export class OrbitoApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code = "api_error",
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "OrbitoApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export class OrbitoApiClient {
  private readonly baseUrl: string;
  private readonly token: string | null;

  constructor(baseUrl: string, token: string | null) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.token = token;
  }

  private async request<T>(
    path: string,
    init: RequestInit = {},
  ): Promise<T> {
    const headers = new Headers(init.headers);
    if (init.body !== undefined && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (this.token) {
      headers.set("Authorization", `Bearer ${this.token}`);
    }

    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (response.status === 204) {
      return undefined as T;
    }

    const text = await response.text();
    const parsed = text.length > 0 ? (JSON.parse(text) as unknown) : null;

    if (!response.ok) {
      const errBody = (parsed ?? {}) as ApiErrorBody;
      const message =
        errBody.message ??
        (typeof errBody.detail === "string" ? errBody.detail : `Request failed (${response.status})`);
      throw new OrbitoApiError(
        message,
        response.status,
        errBody.code ?? "http_error",
        errBody.details ?? {},
      );
    }

    return parsed as T;
  }

  // --- System ---
  health(): Promise<HealthResponse> {
    return this.request<HealthResponse>("/api/v1/health");
  }

  // --- Preferences & OS Secret Store (ADR-0005) ---
  getPreferences(): Promise<UserPreferences> {
    return this.request<UserPreferences>("/api/v1/preferences");
  }

  updatePreferences(payload: UserPreferencesUpdate): Promise<UserPreferences> {
    return this.request<UserPreferences>("/api/v1/preferences", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  setLlmApiKey(apiKey: string): Promise<UserPreferences> {
    return this.request<UserPreferences>("/api/v1/preferences/llm-api-key", {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    });
  }

  deleteLlmApiKey(): Promise<UserPreferences> {
    return this.request<UserPreferences>("/api/v1/preferences/llm-api-key", {
      method: "DELETE",
    });
  }

  // --- Goals ---
  listGoals(includeArchived = false): Promise<Goal[]> {
    return this.request<Goal[]>(`/api/v1/goals?include_archived=${String(includeArchived)}`);
  }

  createGoal(payload: GoalCreate): Promise<Goal> {
    return this.request<Goal>("/api/v1/goals", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateGoal(goalId: string, payload: GoalUpdate): Promise<Goal> {
    return this.request<Goal>(`/api/v1/goals/${goalId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  archiveGoal(goalId: string): Promise<Goal> {
    return this.request<Goal>(`/api/v1/goals/${goalId}/archive`, { method: "POST" });
  }

  unarchiveGoal(goalId: string): Promise<Goal> {
    return this.request<Goal>(`/api/v1/goals/${goalId}/unarchive`, { method: "POST" });
  }

  deleteGoal(goalId: string): Promise<void> {
    return this.request<void>(`/api/v1/goals/${goalId}`, { method: "DELETE" });
  }

  getGoalProgress(goalId: string): Promise<ProgressSummary> {
    return this.request<ProgressSummary>(`/api/v1/goals/${goalId}/progress`);
  }

  // --- Projects ---
  listProjects(includeArchived = false): Promise<Project[]> {
    return this.request<Project[]>(
      `/api/v1/projects?include_archived=${String(includeArchived)}`,
    );
  }

  createProject(payload: ProjectCreate): Promise<Project> {
    return this.request<Project>("/api/v1/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateProject(projectId: string, payload: ProjectUpdate): Promise<Project> {
    return this.request<Project>(`/api/v1/projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  archiveProject(projectId: string): Promise<Project> {
    return this.request<Project>(`/api/v1/projects/${projectId}/archive`, { method: "POST" });
  }

  deleteProject(projectId: string): Promise<void> {
    return this.request<void>(`/api/v1/projects/${projectId}`, { method: "DELETE" });
  }

  getProjectProgress(projectId: string): Promise<ProgressSummary> {
    return this.request<ProgressSummary>(`/api/v1/projects/${projectId}/progress`);
  }

  // --- Milestones ---
  listMilestones(projectId?: string, includeArchived = false): Promise<Milestone[]> {
    const params = new URLSearchParams({ include_archived: String(includeArchived) });
    if (projectId) params.set("project_id", projectId);
    return this.request<Milestone[]>(`/api/v1/milestones?${params.toString()}`);
  }

  createMilestone(payload: MilestoneCreate): Promise<Milestone> {
    return this.request<Milestone>("/api/v1/milestones", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateMilestone(milestoneId: string, payload: MilestoneUpdate): Promise<Milestone> {
    return this.request<Milestone>(`/api/v1/milestones/${milestoneId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  archiveMilestone(milestoneId: string): Promise<Milestone> {
    return this.request<Milestone>(`/api/v1/milestones/${milestoneId}/archive`, {
      method: "POST",
    });
  }

  deleteMilestone(milestoneId: string): Promise<void> {
    return this.request<void>(`/api/v1/milestones/${milestoneId}`, { method: "DELETE" });
  }

  // --- Tasks & Dependencies ---
  listTasks(filters?: {
    projectId?: string;
    milestoneId?: string;
    standaloneOnly?: boolean;
    scheduledDate?: string;
    includeArchived?: boolean;
  }): Promise<Task[]> {
    const params = new URLSearchParams();
    if (filters?.projectId) params.set("project_id", filters.projectId);
    if (filters?.milestoneId) params.set("milestone_id", filters.milestoneId);
    if (filters?.standaloneOnly) params.set("standalone_only", "true");
    if (filters?.scheduledDate) params.set("scheduled_date", filters.scheduledDate);
    if (filters?.includeArchived) params.set("include_archived", "true");
    const qs = params.toString();
    return this.request<Task[]>(`/api/v1/tasks${qs ? `?${qs}` : ""}`);
  }

  createTask(payload: TaskCreate): Promise<Task> {
    return this.request<Task>("/api/v1/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateTask(taskId: string, payload: TaskUpdate): Promise<Task> {
    return this.request<Task>(`/api/v1/tasks/${taskId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  archiveTask(taskId: string, forceUnlinkDependencies = false): Promise<Task> {
    return this.request<Task>(`/api/v1/tasks/${taskId}/archive`, {
      method: "POST",
      body: JSON.stringify({ force_unlink_dependencies: forceUnlinkDependencies }),
    });
  }

  unarchiveTask(taskId: string): Promise<Task> {
    return this.request<Task>(`/api/v1/tasks/${taskId}/unarchive`, { method: "POST" });
  }

  deleteTask(taskId: string): Promise<void> {
    return this.request<void>(`/api/v1/tasks/${taskId}`, { method: "DELETE" });
  }

  listTaskDependencies(taskId: string): Promise<TaskDependency[]> {
    return this.request<TaskDependency[]>(`/api/v1/tasks/${taskId}/dependencies`);
  }

  addTaskDependency(taskId: string, dependsOnTaskId: string): Promise<TaskDependency> {
    return this.request<TaskDependency>(`/api/v1/tasks/${taskId}/dependencies`, {
      method: "POST",
      body: JSON.stringify({ depends_on_task_id: dependsOnTaskId }),
    });
  }

  removeTaskDependency(taskId: string, dependsOnTaskId: string): Promise<void> {
    return this.request<void>(`/api/v1/tasks/${taskId}/dependencies/${dependsOnTaskId}`, {
      method: "DELETE",
    });
  }

  // --- Memories ---
  listMemories(filters?: { status?: string; projectId?: string }): Promise<Memory[]> {
    const params = new URLSearchParams();
    if (filters?.status) params.set("status", filters.status);
    if (filters?.projectId) params.set("project_id", filters.projectId);
    const qs = params.toString();
    return this.request<Memory[]>(`/api/v1/memories${qs ? `?${qs}` : ""}`);
  }

  searchMemories(query: string, projectId?: string): Promise<Memory[]> {
    const params = new URLSearchParams({ include_global: "true" });
    if (query.trim()) params.set("q", query.trim());
    if (projectId) params.set("project_id", projectId);
    return this.request<Memory[]>(`/api/v1/memories/search?${params.toString()}`);
  }

  createMemory(payload: MemoryCreate): Promise<Memory> {
    return this.request<Memory>("/api/v1/memories", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  approveMemory(memoryId: string): Promise<Memory> {
    return this.request<Memory>(`/api/v1/memories/${memoryId}/approve`, { method: "POST" });
  }

  rejectMemory(memoryId: string): Promise<Memory> {
    return this.request<Memory>(`/api/v1/memories/${memoryId}/reject`, { method: "POST" });
  }

  archiveMemory(memoryId: string): Promise<Memory> {
    return this.request<Memory>(`/api/v1/memories/${memoryId}/archive`, { method: "POST" });
  }

  // --- Audit & Undo ---
  listUserActions(limit = 50): Promise<UserActionLog[]> {
    return this.request<UserActionLog[]>(`/api/v1/audit/user-actions?limit=${limit}`);
  }

  undoUserAction(logId: string): Promise<UndoResult> {
    return this.request<UndoResult>(`/api/v1/audit/user-actions/${logId}/undo`, {
      method: "POST",
    });
  }

  listAgentActions(limit = 50, approvalStatus?: string): Promise<AgentActionLog[]> {
    const params = new URLSearchParams({ limit: String(limit) });
    if (approvalStatus) params.set("approval_status", approvalStatus);
    return this.request<AgentActionLog[]>(`/api/v1/audit/agent-actions?${params.toString()}`);
  }

  undoAgentAction(logId: string): Promise<UndoResult> {
    return this.request<UndoResult>(`/api/v1/audit/agent-actions/${logId}/undo`, {
      method: "POST",
    });
  }

  undoAgentProposalGroup(proposalGroupId: string): Promise<UndoResult> {
    return this.request<UndoResult>(
      `/api/v1/audit/agent-proposal-groups/${proposalGroupId}/undo`,
      { method: "POST" },
    );
  }

  // --- Conversations ---
  listConversations(includeArchived = false): Promise<Conversation[]> {
    return this.request<Conversation[]>(
      `/api/v1/conversations?include_archived=${String(includeArchived)}`,
    );
  }

  createConversation(payload: ConversationCreate): Promise<Conversation> {
    return this.request<Conversation>("/api/v1/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  deleteConversation(conversationId: string): Promise<void> {
    return this.request<void>(`/api/v1/conversations/${conversationId}`, { method: "DELETE" });
  }

  listConversationMessages(conversationId: string): Promise<ConversationMessage[]> {
    return this.request<ConversationMessage[]>(
      `/api/v1/conversations/${conversationId}/messages`,
    );
  }

  // --- AI Agent (REST + fetch() SSE per ADR-0004 & Gemini API per ADR-0005) ---
  getLlmHealth(): Promise<LlmHealth> {
    return this.request<LlmHealth>("/api/v1/agent/llm/health");
  }

  startAgentRun(conversationId: string, prompt: string): Promise<AgentRunStart> {
    return this.request<AgentRunStart>(`/api/v1/conversations/${conversationId}/runs`, {
      method: "POST",
      body: JSON.stringify({ prompt }),
    });
  }

  getAgentRun(runId: string): Promise<AgentRunState> {
    return this.request<AgentRunState>(`/api/v1/agent/runs/${runId}`);
  }

  submitAgentDecision(
    runId: string,
    decision: AgentDecisionKind,
    selectedLogIds: string[] = [],
  ): Promise<AgentRunState> {
    return this.request<AgentRunState>(`/api/v1/agent/runs/${runId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, selected_log_ids: selectedLogIds }),
    });
  }

  cancelAgentRun(runId: string): Promise<AgentRunState> {
    return this.request<AgentRunState>(`/api/v1/agent/runs/${runId}/cancel`, {
      method: "POST",
    });
  }

  /**
   * Consume typed SSE events using fetch() + ReadableStream so ORBITO_AUTH_TOKEN can be
   * sent in the Authorization header (browser EventSource cannot attach custom headers).
   */
  async streamAgentRunEvents(
    runId: string,
    onEvent: (evt: AgentSseEvent) => void,
    signal?: AbortSignal,
  ): Promise<void> {
    const headers = new Headers({ Accept: "text/event-stream" });
    if (this.token) {
      headers.set("Authorization", `Bearer ${this.token}`);
    }
    const response = await fetch(`${this.baseUrl}/api/v1/agent/runs/${runId}/events`, {
      method: "GET",
      headers,
      signal,
    });
    if (!response.ok) {
      throw new OrbitoApiError(
        `SSE stream failed (${response.status})`,
        response.status,
        "sse_error",
      );
    }
    if (!response.body) return;

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    const flushFrame = (rawFrame: string) => {
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of rawFrame.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) return;
      try {
        const parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
        onEvent({ event: eventName, data: parsed });
      } catch {
        onEvent({ event: eventName, data: { raw: dataLines.join("\n") } });
      }
    };

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split(/\r?\n\r?\n/);
        buffer = parts.pop() ?? "";
        for (const frame of parts) {
          if (frame.trim()) flushFrame(frame);
        }
      }
      if (buffer.trim()) flushFrame(buffer);
    } finally {
      reader.releaseLock();
    }
  }
}
