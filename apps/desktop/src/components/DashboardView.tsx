import { useState } from "react";
import {
  Archive,
  Calendar,
  CheckCircle2,
  Circle,
  Edit3,
  Inbox,
  Link2,
  Plus,
  Trash2,
} from "lucide-react";

import type { Milestone, Priority, Project, Task, TaskStatus } from "../api/types";

type DashboardTab = "today" | "inbox" | "all" | "blocked";

interface DashboardViewProps {
  todayIso: string;
  tasks: Task[];
  projects: Project[];
  milestones: Milestone[];
  onQuickAdd: (payload: {
    title: string;
    project_id: string | null;
    milestone_id: string | null;
    scheduled_date: string | null;
    priority: Priority;
  }) => Promise<void>;
  onChangeStatus: (task: Task, status: TaskStatus) => Promise<void>;
  onEditTask: (task: Task) => void;
  onArchiveTask: (task: Task) => Promise<void>;
  onDeleteTask: (task: Task) => Promise<void>;
}

const PRIORITY_BADGE: Record<Priority, string> = {
  low: "bg-slate-100 text-slate-600",
  medium: "bg-blue-50 text-blue-700",
  high: "bg-amber-50 text-amber-700",
  urgent: "bg-red-50 text-red-700",
};

export function DashboardView({
  todayIso,
  tasks,
  projects,
  milestones,
  onQuickAdd,
  onChangeStatus,
  onEditTask,
  onArchiveTask,
  onDeleteTask,
}: DashboardViewProps) {
  const [activeSubTab, setActiveSubTab] = useState<DashboardTab>("today");
  const [title, setTitle] = useState("");
  const [projectId, setProjectId] = useState("");
  const [milestoneId, setMilestoneId] = useState("");
  const [priority, setPriority] = useState<Priority>("medium");
  const [scheduleToday, setScheduleToday] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const projectById = new Map(projects.map((p) => [p.id, p]));
  const availableMilestones = milestones.filter(
    (m) => projectId !== "" && m.project_id === projectId,
  );

  const todayTasks = tasks.filter(
    (t) =>
      t.scheduled_date === todayIso ||
      (t.due_date !== null && t.due_date <= todayIso && t.status !== "done"),
  );
  const inboxTasks = tasks.filter((t) => t.is_standalone);
  const blockedTasks = tasks.filter(
    (t) => t.status !== "done" && (t.is_blocked_by_dependencies || t.status === "blocked"),
  );
  const doneTodayCount = todayTasks.filter((t) => t.status === "done").length;

  const visibleTasks =
    activeSubTab === "today"
      ? todayTasks
      : activeSubTab === "inbox"
        ? inboxTasks
        : activeSubTab === "blocked"
          ? blockedTasks
          : tasks;

  async function handleQuickAddSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim()) return;
    setSubmitting(true);
    try {
      await onQuickAdd({
        title: title.trim(),
        project_id: projectId || null,
        milestone_id: milestoneId || null,
        scheduled_date: scheduleToday ? todayIso : null,
        priority,
      });
      setTitle("");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Today ({todayIso})</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{todayTasks.length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Completed Today</p>
          <p className="mt-1 text-2xl font-bold text-emerald-600">{doneTodayCount}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Blocked Tasks</p>
          <p className="mt-1 text-2xl font-bold text-amber-600">{blockedTasks.length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Standalone Inbox</p>
          <p className="mt-1 text-2xl font-bold text-indigo-600">{inboxTasks.length}</p>
        </div>
      </div>

      {/* Quick Add Task Bar */}
      <form
        onSubmit={handleQuickAddSubmit}
        className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-800">Quick Capture Task</h2>
          <label className="inline-flex items-center gap-1.5 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={scheduleToday}
              onChange={(e) => setScheduleToday(e.target.checked)}
              className="rounded border-slate-300"
            />
            Schedule for today ({todayIso})
          </label>
        </div>
        <div className="flex flex-col gap-2 md:flex-row">
          <input
            type="text"
            placeholder="Add a task for today or standalone inbox..."
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <select
            aria-label="Task project"
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value);
              setMilestoneId("");
            }}
            className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
          >
            <option value="">Standalone / Inbox</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
          {projectId !== "" && (
            <select
              aria-label="Task milestone"
              value={milestoneId}
              onChange={(e) => setMilestoneId(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
            >
              <option value="">No milestone</option>
              {availableMilestones.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.title}
                </option>
              ))}
            </select>
          )}
          <select
            aria-label="Task priority"
            value={priority}
            onChange={(e) => setPriority(e.target.value as Priority)}
            className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
          >
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="urgent">urgent</option>
          </select>
          <button
            type="submit"
            disabled={submitting || !title.trim()}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
          >
            <Plus className="h-4 w-4" />
            Add Task
          </button>
        </div>
      </form>

      {/* Dashboard Task Management Tabs */}
      <div className="rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center gap-1 border-b border-slate-200 px-4 pt-3">
          {(
            [
              ["today", `Today (${todayTasks.length})`],
              ["inbox", `Standalone Inbox (${inboxTasks.length})`],
              ["all", `All Active (${tasks.length})`],
              ["blocked", `Blocked (${blockedTasks.length})`],
            ] as const
          ).map(([tabId, label]) => (
            <button
              key={tabId}
              type="button"
              onClick={() => setActiveSubTab(tabId)}
              className={`border-b-2 px-3 pb-2.5 text-sm font-medium transition-colors ${
                activeSubTab === tabId
                  ? "border-indigo-600 text-indigo-600"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {visibleTasks.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No tasks match this view yet. Add one above or switch tabs.
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {visibleTasks.map((task) => {
              const project = task.project_id ? projectById.get(task.project_id) : undefined;
              const isDone = task.status === "done";
              return (
                <li
                  key={task.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-slate-50"
                >
                  <div className="flex min-w-0 flex-1 items-start gap-3">
                    <button
                      type="button"
                      onClick={() => void onChangeStatus(task, isDone ? "todo" : "done")}
                      aria-label={`Toggle status for ${task.title}`}
                      className="mt-0.5 text-slate-400 hover:text-emerald-600"
                    >
                      {isDone ? (
                        <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                      ) : (
                        <Circle className="h-5 w-5" />
                      )}
                    </button>
                    <div className="min-w-0">
                      <p
                        className={`text-sm font-medium ${
                          isDone ? "text-slate-400 line-through" : "text-slate-900"
                        }`}
                      >
                        {task.title}
                      </p>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
                        <span
                          className={`rounded px-1.5 py-0.5 font-medium ${PRIORITY_BADGE[task.priority]}`}
                        >
                          {task.priority}
                        </span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">
                          {task.status}
                        </span>
                        {task.is_standalone ? (
                          <span className="inline-flex items-center gap-1 rounded bg-indigo-50 px-1.5 py-0.5 text-indigo-700">
                            <Inbox className="h-3 w-3" />
                            Standalone
                          </span>
                        ) : (
                          project && (
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
                              {project.title}
                            </span>
                          )
                        )}
                        {task.scheduled_date && (
                          <span className="inline-flex items-center gap-1 text-slate-500">
                            <Calendar className="h-3 w-3" />
                            {task.scheduled_date}
                          </span>
                        )}
                        {task.is_blocked_by_dependencies && (
                          <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-800">
                            <Link2 className="h-3 w-3" />
                            Blocked ({task.blocking_task_ids.length})
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => onEditTask(task)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => void onArchiveTask(task)}
                      aria-label={`Archive ${task.title}`}
                      className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-amber-50 hover:text-amber-700"
                    >
                      <Archive className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => void onDeleteTask(task)}
                      aria-label={`Delete ${task.title}`}
                      className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-red-50 hover:text-red-700"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
