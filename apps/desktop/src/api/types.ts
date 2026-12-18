/**
 * Strict TypeScript DTO contracts mirrored from FastAPI Phase 2 OpenAPI schemas.
 */

export type HierarchyStatus = "planned" | "active" | "paused" | "completed" | "cancelled";
export type TaskStatus = "todo" | "in_progress" | "blocked" | "done" | "cancelled";
export type Priority = "low" | "medium" | "high" | "urgent";
export type ApprovalMode = "always_ask" | "auto_tier1";
export type MemoryType = "preference" | "constraint" | "fact" | "project_note";
export type MemoryStatus = "pending_review" | "active" | "rejected";
export type UserActionType =
  | "create"
  | "update"
  | "archive"
  | "unarchive"
  | "delete"
  | "add_dep"
  | "remove_dep"
  | "undo";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

export interface Goal {
  id: string;
  title: string;
  description: string | null;
  status: HierarchyStatus;
  target_date: string | null;
  version: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface GoalCreate {
  title: string;
  description?: string | null;
  status?: HierarchyStatus;
  target_date?: string | null;
}

export interface GoalUpdate {
  title?: string;
  description?: string | null;
  status?: HierarchyStatus;
  target_date?: string | null;
}

export interface Project {
  id: string;
  goal_id: string | null;
  title: string;
  description: string | null;
  status: HierarchyStatus;
  priority: Priority;
  version: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectCreate {
  goal_id?: string | null;
  title: string;
  description?: string | null;
  status?: HierarchyStatus;
  priority?: Priority;
}

export interface ProjectUpdate {
  goal_id?: string | null;
  title?: string;
  description?: string | null;
  status?: HierarchyStatus;
  priority?: Priority;
}

export interface Milestone {
  id: string;
  project_id: string;
  title: string;
  description: string | null;
  status: HierarchyStatus;
  target_date: string | null;
  version: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface MilestoneCreate {
  project_id: string;
  title: string;
  description?: string | null;
  status?: HierarchyStatus;
  target_date?: string | null;
}

export interface MilestoneUpdate {
  title?: string;
  description?: string | null;
  status?: HierarchyStatus;
  target_date?: string | null;
}

export interface Task {
  id: string;
  project_id: string | null;
  milestone_id: string | null;
  title: string;
  description: string | null;
  status: TaskStatus;
  priority: Priority;
  scheduled_date: string | null;
  due_date: string | null;
  version: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
  is_standalone: boolean;
  is_blocked_by_dependencies: boolean;
  blocking_task_ids: string[];
}

export interface TaskCreate {
  project_id?: string | null;
  milestone_id?: string | null;
  title: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: Priority;
  scheduled_date?: string | null;
  due_date?: string | null;
}

export interface TaskUpdate {
  project_id?: string | null;
  milestone_id?: string | null;
  title?: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: Priority;
  scheduled_date?: string | null;
  due_date?: string | null;
}

export interface TaskDependency {
  task_id: string;
  depends_on_task_id: string;
  created_at: string;
}

export interface DependentTaskSummary {
  id: string;
  title: string;
  status: TaskStatus;
}

export interface ProgressSummary {
  entity_type: "goal" | "project" | "milestone";
  entity_id: string;
  total_tasks: number;
  completed_tasks: number;
  in_progress_tasks: number;
  blocked_tasks: number;
  completion_ratio: number;
}

export interface UserPreferences {
  id: number;
  llm_base_url: string;
  llm_model: string;
  llm_api_key_configured: boolean;
  llm_api_key_masked: string | null;
  timezone: string;
  work_day_start: string;
  work_day_end: string;
  default_approval_mode: ApprovalMode;
  updated_at: string;
}

export interface UserPreferencesUpdate {
  llm_base_url?: string;
  llm_model?: string;
  timezone?: string;
  work_day_start?: string;
  work_day_end?: string;
  default_approval_mode?: ApprovalMode;
}

export interface LlmApiKeyUpdate {
  api_key: string;
}

export interface Memory {
  id: string;
  project_id: string | null;
  source_conversation_id: string | null;
  content: string;
  memory_type: MemoryType;
  status: MemoryStatus;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface MemoryCreate {
  content: string;
  memory_type?: MemoryType;
  project_id?: string | null;
  source_conversation_id?: string | null;
}

export interface UserActionLog {
  id: string;
  batch_id: string | null;
  action_type: UserActionType;
  target_entity_type: string;
  target_entity_id: string;
  target_title: string | null;
  after_version: number | null;
  before_state_json: string | null;
  after_state_json: string | null;
  undone_at: string | null;
  undo_of_log_id: string | null;
  created_at: string;
}

export interface UndoResult {
  undone_log_ids: string[];
  undo_log_ids: string[];
  batch_id: string | null;
}

export interface ApiErrorBody {
  code?: string;
  message?: string;
  detail?: string;
  details?: Record<string, unknown>;
}

// --- Conversations & AI Agent (Phase 4) ---

export type MessageRole = "user" | "assistant" | "system";
export type AgentRiskLevel = "tier0" | "tier1" | "tier2";
export type AgentApprovalStatus =
  | "proposed"
  | "awaiting_approval"
  | "approved"
  | "rejected"
  | "executed"
  | "failed";
export type AgentRunStatus =
  | "queued"
  | "running"
  | "awaiting_approval"
  | "resuming"
  | "completed"
  | "failed"
  | "cancelled";
export type AgentDecisionKind = "approve_all" | "approve_selected" | "reject_all";

export interface Conversation {
  id: string;
  goal_id: string | null;
  project_id: string | null;
  title: string;
  summary: string | null;
  summary_updated_at: string | null;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationCreate {
  title?: string;
  goal_id?: string | null;
  project_id?: string | null;
}

export interface ConversationMessage {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string;
  proposal_group_id: string | null;
  created_at: string;
}

export interface AgentActionLog {
  id: string;
  conversation_id: string | null;
  run_id: string;
  proposal_group_id: string;
  tool_name: string;
  action_type: string;
  risk_level: AgentRiskLevel;
  approval_status: AgentApprovalStatus;
  target_entity_type: string;
  target_entity_id: string | null;
  target_title: string | null;
  after_version: number | null;
  request_payload_json: string;
  before_state_json: string | null;
  after_state_json: string | null;
  error_message: string | null;
  decided_at: string | null;
  executed_at: string | null;
  undone_at: string | null;
  undo_of_log_id: string | null;
  created_at: string;
}

export interface LlmHealth {
  online: boolean;
  provider: string;
  base_url: string;
  configured_model: string;
  api_key_configured: boolean;
  model_available: boolean;
  available_models: string[];
  error: string | null;
}

export interface AgentRunStart {
  run_id: string;
  conversation_id: string;
  status: AgentRunStatus;
}

export interface AgentRunState {
  run_id: string;
  conversation_id: string;
  status: AgentRunStatus;
  proposal_group_id: string | null;
  assistant_message: string | null;
  proposals: AgentActionLog[];
  error: string | null;
}

export interface AgentSseEvent {
  event: string;
  data: Record<string, unknown>;
}
