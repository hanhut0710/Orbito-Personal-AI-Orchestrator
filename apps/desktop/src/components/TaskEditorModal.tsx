import { useEffect, useState } from "react";
import { Link2, Plus, Trash2, X } from "lucide-react";

import { OrbitoApiClient, OrbitoApiError } from "../api/client";
import type {
  Milestone,
  Priority,
  Project,
  Task,
  TaskDependency,
  TaskStatus,
} from "../api/types";

interface TaskEditorModalProps {
  client: OrbitoApiClient;
  task: Task;
  allTasks: Task[];
  projects: Project[];
  milestones: Milestone[];
  onClose: () => void;
  onSaved: () => Promise<void>;
}

const TASK_STATUSES: TaskStatus[] = ["todo", "in_progress", "blocked", "done", "cancelled"];
const PRIORITIES: Priority[] = ["low", "medium", "high", "urgent"];

export function TaskEditorModal({
  client,
  task,
  allTasks,
  projects,
  milestones,
  onClose,
  onSaved,
}: TaskEditorModalProps) {
  const [title, setTitle] = useState(task.title);
  const [description, setDescription] = useState(task.description ?? "");
  const [status, setStatus] = useState<TaskStatus>(task.status);
  const [priority, setPriority] = useState<Priority>(task.priority);
  const [projectId, setProjectId] = useState<string>(task.project_id ?? "");
  const [milestoneId, setMilestoneId] = useState<string>(task.milestone_id ?? "");
  const [scheduledDate, setScheduledDate] = useState(task.scheduled_date ?? "");
  const [dueDate, setDueDate] = useState(task.due_date ?? "");

  const [dependencies, setDependencies] = useState<TaskDependency[]>([]);
  const [selectedPrereqId, setSelectedPrereqId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    client
      .listTaskDependencies(task.id)
      .then((deps) => {
        if (!cancelled) setDependencies(deps);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load dependencies.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [client, task.id]);

  const filteredMilestones = milestones.filter(
    (m) => projectId !== "" && m.project_id === projectId,
  );

  const availablePrereqs = allTasks.filter(
    (candidate) =>
      candidate.id !== task.id &&
      !dependencies.some((dep) => dep.depends_on_task_id === candidate.id),
  );

  const taskTitleById = new Map(allTasks.map((t) => [t.id, t.title]));

  async function handleSave(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await client.updateTask(task.id, {
        title: title.trim(),
        description: description.trim() || null,
        status,
        priority,
        project_id: projectId || null,
        milestone_id: milestoneId || null,
        scheduled_date: scheduledDate || null,
        due_date: dueDate || null,
      });
      await onSaved();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof OrbitoApiError ? err.message : "Failed to save task.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddDependency() {
    if (!selectedPrereqId) return;
    setError(null);
    try {
      const created = await client.addTaskDependency(task.id, selectedPrereqId);
      setDependencies((prev) => [...prev, created]);
      setSelectedPrereqId("");
      await onSaved();
    } catch (err: unknown) {
      setError(err instanceof OrbitoApiError ? err.message : "Failed to add dependency.");
    }
  }

  async function handleRemoveDependency(prereqId: string) {
    setError(null);
    try {
      await client.removeTaskDependency(task.id, prereqId);
      setDependencies((prev) => prev.filter((d) => d.depends_on_task_id !== prereqId));
      await onSaved();
    } catch (err: unknown) {
      setError(err instanceof OrbitoApiError ? err.message : "Failed to remove dependency.");
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Edit Task"
    >
      <div className="w-full max-w-2xl rounded-xl bg-white shadow-xl border border-slate-200 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Edit Task</h2>
            <p className="text-xs text-slate-500">Version {task.version}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close task editor"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSave} className="space-y-4 p-5">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Description</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Status</label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as TaskStatus)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {TASK_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Priority</label>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as Priority)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Project (leave empty for Standalone)
              </label>
              <select
                value={projectId}
                onChange={(e) => {
                  setProjectId(e.target.value);
                  setMilestoneId("");
                }}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">Standalone / Inbox</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Milestone</label>
              <select
                value={milestoneId}
                disabled={projectId === ""}
                onChange={(e) => setMilestoneId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
              >
                <option value="">None (direct project task)</option>
                {filteredMilestones.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.title}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Scheduled Date
              </label>
              <input
                type="date"
                value={scheduledDate}
                onChange={(e) => setScheduledDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Due Date</label>
              <input
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          {/* Dependencies Section */}
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
              <Link2 className="h-4 w-4 text-indigo-600" />
              <span>Task Dependencies (Finish-to-Start, Cross-Project Allowed)</span>
            </div>

            {dependencies.length === 0 ? (
              <p className="mb-2 text-xs text-slate-500">No prerequisites linked.</p>
            ) : (
              <ul className="mb-3 space-y-1.5">
                {dependencies.map((dep) => (
                  <li
                    key={dep.depends_on_task_id}
                    className="flex items-center justify-between rounded bg-white px-2.5 py-1.5 text-xs border border-slate-200"
                  >
                    <span className="truncate font-medium text-slate-800">
                      Depends on: {taskTitleById.get(dep.depends_on_task_id) ?? dep.depends_on_task_id}
                    </span>
                    <button
                      type="button"
                      onClick={() => void handleRemoveDependency(dep.depends_on_task_id)}
                      className="text-red-600 hover:text-red-800"
                      aria-label="Remove dependency"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <div className="flex gap-2">
              <select
                value={selectedPrereqId}
                onChange={(e) => setSelectedPrereqId(e.target.value)}
                className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="">Select prerequisite task...</option>
                {availablePrereqs.map((candidate) => (
                  <option key={candidate.id} value={candidate.id}>
                    {candidate.title} ({candidate.status})
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={!selectedPrereqId}
                onClick={() => void handleAddDependency()}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-40"
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </button>
            </div>
          </div>

          <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {saving ? "Saving..." : "Save Changes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
