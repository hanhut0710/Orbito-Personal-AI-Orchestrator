import { AlertTriangle } from "lucide-react";

import type { DependentTaskSummary, Task } from "../api/types";

interface ArchiveBlockedModalProps {
  task: Task;
  dependentTasks: DependentTaskSummary[];
  onCancel: () => void;
  onConfirmUnlink: () => Promise<void>;
}

export function ArchiveBlockedModal({
  task,
  dependentTasks,
  onCancel,
  onConfirmUnlink,
}: ArchiveBlockedModalProps) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Confirm Archive and Unlink Dependencies"
    >
      <div className="w-full max-w-md rounded-xl border border-amber-200 bg-white p-5 shadow-xl">
        <div className="mb-3 flex items-start gap-3">
          <div className="rounded-full bg-amber-100 p-2 text-amber-700">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-semibold text-slate-900">
              Task Blocks Unfinished Tasks
            </h3>
            <p className="mt-1 text-sm text-slate-600">
              Archiving <span className="font-semibold text-slate-900">{task.title}</span> will
              unlink its prerequisite dependency from the following unfinished task(s):
            </p>
          </div>
        </div>

        <ul className="mb-4 max-h-40 space-y-1.5 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
          {dependentTasks.map((dep) => (
            <li key={dep.id} className="flex items-center justify-between text-slate-800">
              <span className="font-medium">{dep.title}</span>
              <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[11px]">{dep.status}</span>
            </li>
          ))}
        </ul>

        <p className="mb-4 text-xs text-slate-500">
          This operation runs as an atomic batch and can be reverted together using Undo.
        </p>

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => void onConfirmUnlink()}
            className="rounded-lg bg-amber-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-amber-700"
          >
            Confirm Archive &amp; Unlink
          </button>
        </div>
      </div>
    </div>
  );
}
