import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bot,
  Brain,
  FolderKanban,
  History,
  LayoutDashboard,
  RefreshCw,
  RotateCcw,
  Settings,
  ShieldAlert,
} from "lucide-react";

import { OrbitoApiClient, OrbitoApiError } from "./api/client";
import { resolveBackendConfig } from "./api/config";
import type {
  AgentActionLog,
  Conversation,
  DependentTaskSummary,
  Goal,
  LlmHealth,
  Memory,
  MemoryType,
  Milestone,
  Priority,
  Project,
  Task,
  TaskStatus,
  UserActionLog,
  UserPreferences,
  UserPreferencesUpdate,
} from "./api/types";
import { AgentView } from "./components/AgentView";
import { ArchiveBlockedModal } from "./components/ArchiveBlockedModal";
import { AuditUndoView } from "./components/AuditUndoView";
import { DashboardView } from "./components/DashboardView";
import { HierarchyView } from "./components/HierarchyView";
import { MemoriesView } from "./components/MemoriesView";
import { PreferencesView } from "./components/PreferencesView";
import { TaskEditorModal } from "./components/TaskEditorModal";
import { getFriendlyActionTypeLabel, getFriendlyErrorMessage } from "./utils/friendlyLabels";

type NavSection = "dashboard" | "hierarchy" | "agent" | "memories" | "audit" | "preferences";

interface AppProps {
  /** Optional injected client used by automated tests. */
  injectedClient?: OrbitoApiClient;
  /** Optional override for today's ISO date (YYYY-MM-DD) for deterministic tests. */
  todayOverride?: string;
}

function getLocalTodayIso(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function App({ injectedClient, todayOverride }: AppProps = {}) {
  const todayIso = todayOverride ?? getLocalTodayIso();

  const [client, setClient] = useState<OrbitoApiClient | null>(injectedClient ?? null);
  const [backendStatus, setBackendStatus] = useState<"connecting" | "online" | "offline">(
    "connecting",
  );
  const [activeNav, setActiveNav] = useState<NavSection>("dashboard");

  const [goals, setGoals] = useState<Goal[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [milestones, setMilestones] = useState<Milestone[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [pendingMemories, setPendingMemories] = useState<Memory[]>([]);
  const [activeMemories, setActiveMemories] = useState<Memory[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [userLogs, setUserLogs] = useState<UserActionLog[]>([]);
  const [agentLogs, setAgentLogs] = useState<AgentActionLog[]>([]);
  const [llmHealth, setLlmHealth] = useState<LlmHealth | null>(null);
  const [testingLlm, setTestingLlm] = useState(false);
  const [preferences, setPreferences] = useState<UserPreferences | null>(null);

  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [blockedArchive, setBlockedArchive] = useState<{
    task: Task;
    dependents: DependentTaskSummary[];
  } | null>(null);
  const [banner, setBanner] = useState<{ type: "error" | "info"; text: string } | null>(null);
  const [selectedAgentConvId, setSelectedAgentConvId] = useState<string>("");
  const [dismissedApprovalCount, setDismissedApprovalCount] = useState<number | null>(null);

  useEffect(() => {
    if (injectedClient) {
      setClient(injectedClient);
      return;
    }
    let cancelled = false;
    resolveBackendConfig()
      .then((cfg) => {
        if (!cancelled) {
          setClient(new OrbitoApiClient(cfg.baseUrl, cfg.token));
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setBackendStatus("offline");
          setBanner({
            type: "error",
            text: err instanceof Error ? err.message : "Failed to resolve backend config.",
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [injectedClient]);

  const refreshLlmHealth = useCallback(async () => {
    if (!client) return;
    setTestingLlm(true);
    try {
      const health = await client.getLlmHealth();
      setLlmHealth(health);
    } catch {
      setLlmHealth(null);
    } finally {
      setTestingLlm(false);
    }
  }, [client]);

  const refreshWorkspace = useCallback(async () => {
    if (!client) return;
    try {
      await client.health();
      setBackendStatus("online");
      const [g, p, m, t, pendingMem, activeMem, convs, logs, aLogs, prefs] = await Promise.all([
        client.listGoals(false),
        client.listProjects(false),
        client.listMilestones(undefined, false),
        client.listTasks({ includeArchived: false }),
        client.listMemories({ status: "pending_review" }),
        client.searchMemories(""),
        client.listConversations(false),
        client.listUserActions(50),
        client.listAgentActions(50),
        client.getPreferences(),
      ]);
      setGoals(g);
      setProjects(p);
      setMilestones(m);
      setTasks(t);
      setPendingMemories(pendingMem);
      setActiveMemories(activeMem);
      setConversations(convs);
      setUserLogs(logs);
      setAgentLogs(aLogs);
      setPreferences(prefs);
    } catch (err: unknown) {
      setBackendStatus("offline");
      setBanner({
        type: "error",
        text:
          err instanceof Error
            ? `Backend unreachable: ${err.message}`
            : "Cannot connect to local Orbito backend.",
      });
    }
  }, [client]);

  useEffect(() => {
    if (client) {
      void refreshWorkspace();
      void refreshLlmHealth();
    }
  }, [client, refreshWorkspace, refreshLlmHealth]);

  async function runAction(action: () => Promise<void>, successMessage?: string) {
    setBanner(null);
    try {
      await action();
      await refreshWorkspace();
      if (successMessage) {
        setBanner({ type: "info", text: successMessage });
      }
    } catch (err: unknown) {
      setBanner({
        type: "error",
        text: getFriendlyErrorMessage(err, "Thao tác chưa thể hoàn tất."),
      });
    }
  }

  async function handleArchiveTask(task: Task) {
    if (!client) return;
    setBanner(null);
    try {
      await client.archiveTask(task.id, false);
      await refreshWorkspace();
      setBanner({ type: "info", text: `Đã lưu trữ "${task.title}".` });
    } catch (err: unknown) {
      if (err instanceof OrbitoApiError && err.code === "task_blocks_dependents") {
        const dependents = Array.isArray(err.details.dependent_tasks)
          ? (err.details.dependent_tasks as DependentTaskSummary[])
          : [];
        setBlockedArchive({ task, dependents });
        return;
      }
      setBanner({
        type: "error",
        text: getFriendlyErrorMessage(err, "Không thể lưu trữ công việc."),
      });
    }
  }

  const latestUndoableLog = userLogs.find(
    (log) =>
      log.undone_at === null &&
      log.action_type !== "delete" &&
      log.action_type !== "undo",
  );

  const { pendingApprovalsByConv, totalPendingApprovals, firstPendingConvId } = useMemo(() => {
    const byConv: Record<string, number> = {};
    let total = 0;
    let firstConv: string | null = null;
    for (const log of agentLogs) {
      if (log.approval_status === "awaiting_approval") {
        total += 1;
        if (log.conversation_id) {
          byConv[log.conversation_id] = (byConv[log.conversation_id] ?? 0) + 1;
          if (!firstConv) {
            firstConv = log.conversation_id;
          }
        }
      }
    }
    return {
      pendingApprovalsByConv: byConv,
      totalPendingApprovals: total,
      firstPendingConvId: firstConv,
    };
  }, [agentLogs]);

  const showPendingApprovalBanner =
    totalPendingApprovals > 0 && dismissedApprovalCount !== totalPendingApprovals;

  function handleJumpToPendingApprovals() {
    if (firstPendingConvId) {
      setSelectedAgentConvId(firstPendingConvId);
    }
    setActiveNav("agent");
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside className="flex w-60 flex-col border-r border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-4">
          <h1 className="text-lg font-bold tracking-tight text-indigo-700">Orbito</h1>
          <p className="text-xs text-slate-500">Local-First Execution Workspace</p>
        </div>

        <nav className="flex-1 space-y-1 p-3" aria-label="Main navigation">
          {(
            [
              ["dashboard", "Dashboard", LayoutDashboard, null],
              ["hierarchy", "Goals & Projects", FolderKanban, null],
              ["agent", "AI Agent", Bot, totalPendingApprovals > 0 ? totalPendingApprovals : null],
              [
                "memories",
                "Memories",
                Brain,
                pendingMemories.length > 0 ? pendingMemories.length : null,
              ],
              ["audit", "Audit & Undo", History, null],
              ["preferences", "Preferences", Settings, null],
            ] as const
          ).map(([id, label, Icon, badge]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveNav(id)}
              className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                activeNav === id
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4" />
                {label}
              </span>
              {badge !== null && (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
                  {badge}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="border-t border-slate-200 px-4 py-3 text-xs">
          <div className="flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                backendStatus === "online"
                  ? "bg-emerald-500"
                  : backendStatus === "connecting"
                    ? "bg-amber-400"
                    : "bg-red-500"
              }`}
            />
            <span className="font-medium text-slate-700">
              Backend: {backendStatus}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3.5">
          <h2 className="text-base font-semibold capitalize text-slate-900">{activeNav}</h2>
          <div className="flex items-center gap-2">
            {latestUndoableLog && client && (
              <button
                type="button"
                onClick={() =>
                  void runAction(async () => {
                    await client.undoUserAction(latestUndoableLog.id);
                  }, "Đã hoàn tác thao tác gần nhất.")
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Undo Last ({getFriendlyActionTypeLabel(latestUndoableLog.action_type)})
              </button>
            )}
            <button
              type="button"
              onClick={() => void refreshWorkspace()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </header>

        <main className="min-w-0 flex-1 p-6">
          {showPendingApprovalBanner && (
            <div
              role="status"
              className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm text-amber-900"
            >
              <span className="flex items-center gap-2 font-medium">
                <ShieldAlert className="h-4 w-4 shrink-0 text-amber-700" />
                Bạn có {totalPendingApprovals} đề xuất từ Trợ lý AI đang chờ duyệt.
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleJumpToPendingApprovals}
                  className="rounded-md bg-amber-600 px-3 py-1 text-xs font-semibold text-white hover:bg-amber-700"
                >
                  Xem &amp; duyệt ngay
                </button>
                <button
                  type="button"
                  onClick={() => setDismissedApprovalCount(totalPendingApprovals)}
                  className="text-xs font-semibold text-amber-800 underline"
                >
                  Ẩn
                </button>
              </div>
            </div>
          )}

          {banner && (
            <div
              role="alert"
              className={`mb-4 flex items-center justify-between rounded-lg border px-4 py-2.5 text-sm ${
                banner.type === "error"
                  ? "border-red-200 bg-red-50 text-red-800"
                  : "border-emerald-200 bg-emerald-50 text-emerald-800"
              }`}
            >
              <span>{banner.text}</span>
              <button
                type="button"
                onClick={() => setBanner(null)}
                className="text-xs font-semibold underline"
              >
                Dismiss
              </button>
            </div>
          )}

          {activeNav === "dashboard" && client && (
            <DashboardView
              todayIso={todayIso}
              tasks={tasks}
              projects={projects}
              milestones={milestones}
              onQuickAdd={async (payload: {
                title: string;
                project_id: string | null;
                milestone_id: string | null;
                scheduled_date: string | null;
                priority: Priority;
              }) => {
                await runAction(async () => {
                  await client.createTask(payload);
                }, "Task added.");
              }}
              onChangeStatus={async (task: Task, status: TaskStatus) => {
                await runAction(async () => {
                  await client.updateTask(task.id, { status });
                });
              }}
              onEditTask={(task) => setEditingTask(task)}
              onArchiveTask={handleArchiveTask}
              onDeleteTask={async (task) => {
                await runAction(async () => {
                  await client.deleteTask(task.id);
                }, `Permanently deleted "${task.title}".`);
              }}
            />
          )}

          {activeNav === "hierarchy" && client && (
            <HierarchyView
              goals={goals}
              projects={projects}
              milestones={milestones}
              tasks={tasks}
              onCreateGoal={async (title) => {
                await runAction(async () => {
                  await client.createGoal({ title });
                }, "Goal created.");
              }}
              onArchiveGoal={async (goalId) => {
                await runAction(async () => {
                  await client.archiveGoal(goalId);
                }, "Goal archived.");
              }}
              onDeleteGoal={async (goalId) => {
                await runAction(async () => {
                  await client.deleteGoal(goalId);
                }, "Goal deleted.");
              }}
              onCreateProject={async (title, goalId) => {
                await runAction(async () => {
                  await client.createProject({ title, goal_id: goalId });
                }, "Project created.");
              }}
              onArchiveProject={async (projectId) => {
                await runAction(async () => {
                  await client.archiveProject(projectId);
                }, "Project archived.");
              }}
              onDeleteProject={async (projectId) => {
                await runAction(async () => {
                  await client.deleteProject(projectId);
                }, "Project deleted.");
              }}
              onCreateMilestone={async (title, projectId) => {
                await runAction(async () => {
                  await client.createMilestone({ title, project_id: projectId });
                }, "Milestone created.");
              }}
              onDeleteMilestone={async (milestoneId) => {
                await runAction(async () => {
                  await client.deleteMilestone(milestoneId);
                }, "Milestone deleted.");
              }}
              onEditTask={(task) => setEditingTask(task)}
            />
          )}

          {activeNav === "agent" && client && (
            <AgentView
              client={client}
              conversations={conversations}
              agentLogs={agentLogs}
              pendingApprovalsByConv={pendingApprovalsByConv}
              selectedConvId={selectedAgentConvId}
              onSelectConvId={setSelectedAgentConvId}
              goals={goals}
              projects={projects}
              llmHealth={llmHealth}
              testingLlm={testingLlm}
              onRefreshLlmHealth={refreshLlmHealth}
              onOpenPreferences={() => setActiveNav("preferences")}
              onWorkspaceMutated={refreshWorkspace}
            />
          )}

          {activeNav === "memories" && client && (
            <MemoriesView
              pendingMemories={pendingMemories}
              activeMemories={activeMemories}
              projects={projects}
              onCreateMemory={async (payload: {
                content: string;
                memory_type: MemoryType;
                project_id: string | null;
              }) => {
                await runAction(async () => {
                  await client.createMemory(payload);
                }, "Memory saved.");
              }}
              onApprove={async (memoryId) => {
                await runAction(async () => {
                  await client.approveMemory(memoryId);
                }, "Memory approved and activated.");
              }}
              onReject={async (memoryId) => {
                await runAction(async () => {
                  await client.rejectMemory(memoryId);
                }, "Memory rejected.");
              }}
              onArchive={async (memoryId) => {
                await runAction(async () => {
                  await client.archiveMemory(memoryId);
                }, "Memory archived.");
              }}
              onSearch={async (query, projectId) => {
                setBanner(null);
                try {
                  const hits = await client.searchMemories(query, projectId || undefined);
                  setActiveMemories(hits);
                } catch (err: unknown) {
                  setBanner({
                    type: "error",
                    text: err instanceof Error ? err.message : "Memory search failed.",
                  });
                }
              }}
            />
          )}

          {activeNav === "audit" && client && (
            <AuditUndoView
              userLogs={userLogs}
              agentLogs={agentLogs}
              onUndoUserLog={async (logId) => {
                await runAction(async () => {
                  await client.undoUserAction(logId);
                }, "Action undone successfully.");
              }}
              onUndoAgentLog={async (logId) => {
                await runAction(async () => {
                  await client.undoAgentAction(logId);
                }, "Agent action undone successfully.");
              }}
              onUndoAgentGroup={async (groupId) => {
                await runAction(async () => {
                  await client.undoAgentProposalGroup(groupId);
                }, "Agent proposal group undone atomically.");
              }}
            />
          )}

          {activeNav === "preferences" && client && (
            <PreferencesView
              key={preferences?.updated_at ?? "loading"}
              preferences={preferences}
              llmHealth={llmHealth}
              testingLlm={testingLlm}
              onSave={async (payload: UserPreferencesUpdate) => {
                await runAction(async () => {
                  await client.updatePreferences(payload);
                  await refreshLlmHealth();
                }, "Preferences saved.");
              }}
              onSaveApiKey={async (apiKey: string) => {
                await runAction(async () => {
                  await client.setLlmApiKey(apiKey);
                  await refreshLlmHealth();
                }, "Gemini API key saved to Windows Credential Manager.");
              }}
              onDeleteApiKey={async () => {
                await runAction(async () => {
                  await client.deleteLlmApiKey();
                  await refreshLlmHealth();
                }, "Gemini API key removed from Windows Credential Manager.");
              }}
              onTestConnection={refreshLlmHealth}
            />
          )}
        </main>
      </div>

      {editingTask && client && (
        <TaskEditorModal
          client={client}
          task={editingTask}
          allTasks={tasks}
          projects={projects}
          milestones={milestones}
          onClose={() => setEditingTask(null)}
          onSaved={refreshWorkspace}
        />
      )}

      {blockedArchive && client && (
        <ArchiveBlockedModal
          task={blockedArchive.task}
          dependentTasks={blockedArchive.dependents}
          onCancel={() => setBlockedArchive(null)}
          onConfirmUnlink={async () => {
            const target = blockedArchive.task;
            setBlockedArchive(null);
            await runAction(async () => {
              await client.archiveTask(target.id, true);
            }, `Archived "${target.title}" and unlinked dependencies.`);
          }}
        />
      )}
    </div>
  );
}
export default App;
