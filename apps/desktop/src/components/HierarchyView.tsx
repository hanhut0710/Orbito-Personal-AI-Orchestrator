import { useState } from "react";
import { Archive, FolderKanban, Plus, Target, Trash2 } from "lucide-react";

import type { Goal, Milestone, Project, Task } from "../api/types";

interface HierarchyViewProps {
  goals: Goal[];
  projects: Project[];
  milestones: Milestone[];
  tasks: Task[];
  onCreateGoal: (title: string) => Promise<void>;
  onArchiveGoal: (goalId: string) => Promise<void>;
  onDeleteGoal: (goalId: string) => Promise<void>;
  onCreateProject: (title: string, goalId: string | null) => Promise<void>;
  onArchiveProject: (projectId: string) => Promise<void>;
  onDeleteProject: (projectId: string) => Promise<void>;
  onCreateMilestone: (title: string, projectId: string) => Promise<void>;
  onDeleteMilestone: (milestoneId: string) => Promise<void>;
  onEditTask: (task: Task) => void;
}

export function HierarchyView({
  goals,
  projects,
  milestones,
  tasks,
  onCreateGoal,
  onArchiveGoal,
  onDeleteGoal,
  onCreateProject,
  onArchiveProject,
  onDeleteProject,
  onCreateMilestone,
  onDeleteMilestone,
  onEditTask,
}: HierarchyViewProps) {
  const [goalTitle, setGoalTitle] = useState("");
  const [projectTitle, setProjectTitle] = useState("");
  const [projectGoalId, setProjectGoalId] = useState("");
  const [milestoneTitle, setMilestoneTitle] = useState("");
  const [milestoneProjectId, setMilestoneProjectId] = useState("");

  function computeProjectProgress(projectId: string): { done: number; total: number; pct: number } {
    const projectTasks = tasks.filter(
      (t) => t.project_id === projectId && t.status !== "cancelled",
    );
    const done = projectTasks.filter((t) => t.status === "done").length;
    const total = projectTasks.length;
    return { done, total, pct: total > 0 ? Math.round((done / total) * 100) : 0 };
  }

  return (
    <div className="space-y-6">
      {/* Creation Row */}
      <div className="grid gap-4 lg:grid-cols-3">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!goalTitle.trim()) return;
            void onCreateGoal(goalTitle.trim()).then(() => setGoalTitle(""));
          }}
          className="rounded-xl border border-slate-200 bg-white p-4"
        >
          <h3 className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-slate-800">
            <Target className="h-4 w-4 text-indigo-600" />
            New Goal
          </h3>
          <div className="flex gap-2">
            <input
              type="text"
              placeholder="Goal title..."
              value={goalTitle}
              onChange={(e) => setGoalTitle(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
            >
              <Plus className="h-3.5 w-3.5" /> Add
            </button>
          </div>
        </form>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!projectTitle.trim()) return;
            void onCreateProject(projectTitle.trim(), projectGoalId || null).then(() =>
              setProjectTitle(""),
            );
          }}
          className="rounded-xl border border-slate-200 bg-white p-4"
        >
          <h3 className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-slate-800">
            <FolderKanban className="h-4 w-4 text-indigo-600" />
            New Project
          </h3>
          <div className="space-y-2">
            <input
              type="text"
              placeholder="Project title..."
              value={projectTitle}
              onChange={(e) => setProjectTitle(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
            />
            <div className="flex gap-2">
              <select
                value={projectGoalId}
                onChange={(e) => setProjectGoalId(e.target.value)}
                className="flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              >
                <option value="">No Goal (Standalone Project)</option>
                {goals.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.title}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
              >
                <Plus className="h-3.5 w-3.5" /> Add
              </button>
            </div>
          </div>
        </form>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!milestoneTitle.trim() || !milestoneProjectId) return;
            void onCreateMilestone(milestoneTitle.trim(), milestoneProjectId).then(() =>
              setMilestoneTitle(""),
            );
          }}
          className="rounded-xl border border-slate-200 bg-white p-4"
        >
          <h3 className="mb-2 text-sm font-semibold text-slate-800">New Milestone</h3>
          <div className="space-y-2">
            <input
              type="text"
              placeholder="Milestone title..."
              value={milestoneTitle}
              onChange={(e) => setMilestoneTitle(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
            />
            <div className="flex gap-2">
              <select
                value={milestoneProjectId}
                onChange={(e) => setMilestoneProjectId(e.target.value)}
                className="flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              >
                <option value="">Select Project...</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                disabled={!milestoneProjectId}
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
              >
                <Plus className="h-3.5 w-3.5" /> Add
              </button>
            </div>
          </div>
        </form>
      </div>

      {/* Goals List */}
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-800">Goals ({goals.length})</h3>
        {goals.length === 0 ? (
          <p className="text-xs text-slate-500">No goals created yet.</p>
        ) : (
          <div className="space-y-2">
            {goals.map((g) => (
              <div
                key={g.id}
                className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2"
              >
                <div>
                  <p className="text-sm font-medium text-slate-900">{g.title}</p>
                  <p className="text-xs text-slate-500">
                    {g.status} • {projects.filter((p) => p.goal_id === g.id).length} project(s)
                  </p>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => void onArchiveGoal(g.id)}
                    className="rounded border border-slate-200 p-1.5 text-slate-600 hover:bg-amber-50 hover:text-amber-700"
                    aria-label={`Archive goal ${g.title}`}
                  >
                    <Archive className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => void onDeleteGoal(g.id)}
                    className="rounded border border-slate-200 p-1.5 text-slate-600 hover:bg-red-50 hover:text-red-700"
                    aria-label={`Delete goal ${g.title}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Projects + Milestones + Tasks Tree */}
      <section className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-800">Projects ({projects.length})</h3>
        {projects.map((p) => {
          const prog = computeProjectProgress(p.id);
          const projMilestones = milestones.filter((m) => m.project_id === p.id);
          const projTasks = tasks.filter((t) => t.project_id === p.id);
          return (
            <div key={p.id} className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="text-base font-semibold text-slate-900">{p.title}</h4>
                  <p className="text-xs text-slate-500">
                    {p.priority} priority • {prog.done}/{prog.total} tasks done ({prog.pct}%)
                  </p>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => void onArchiveProject(p.id)}
                    className="rounded border border-slate-200 p-1.5 text-slate-600 hover:bg-amber-50 hover:text-amber-700"
                    aria-label={`Archive project ${p.title}`}
                  >
                    <Archive className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => void onDeleteProject(p.id)}
                    className="rounded border border-slate-200 p-1.5 text-slate-600 hover:bg-red-50 hover:text-red-700"
                    aria-label={`Delete project ${p.title}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full bg-indigo-600 transition-all"
                  style={{ width: `${prog.pct}%` }}
                />
              </div>

              {projMilestones.length > 0 && (
                <div className="mt-3 space-y-2">
                  {projMilestones.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-slate-800">{m.title}</span>
                        <button
                          type="button"
                          onClick={() => void onDeleteMilestone(m.id)}
                          className="text-slate-400 hover:text-red-600"
                          aria-label={`Delete milestone ${m.title}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <ul className="mt-1.5 space-y-1">
                        {projTasks
                          .filter((t) => t.milestone_id === m.id)
                          .map((t) => (
                            <li key={t.id}>
                              <button
                                type="button"
                                onClick={() => onEditTask(t)}
                                className="text-xs text-slate-700 hover:text-indigo-600 hover:underline"
                              >
                                • {t.title} ({t.status})
                              </button>
                            </li>
                          ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}

              {projTasks.some((t) => t.milestone_id === null) && (
                <div className="mt-3">
                  <p className="text-xs font-medium text-slate-500">Direct Project Tasks</p>
                  <ul className="mt-1 space-y-1">
                    {projTasks
                      .filter((t) => t.milestone_id === null)
                      .map((t) => (
                        <li key={t.id}>
                          <button
                            type="button"
                            onClick={() => onEditTask(t)}
                            className="text-xs text-slate-700 hover:text-indigo-600 hover:underline"
                          >
                            • {t.title} ({t.status})
                          </button>
                        </li>
                      ))}
                  </ul>
                </div>
              )}
            </div>
          );
        })}
      </section>
    </div>
  );
}
