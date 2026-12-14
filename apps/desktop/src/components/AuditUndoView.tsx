import { useState } from "react";
import { RotateCcw } from "lucide-react";

import type { AgentActionLog, UserActionLog } from "../api/types";

interface AuditUndoViewProps {
  userLogs: UserActionLog[];
  agentLogs: AgentActionLog[];
  onUndoUserLog: (logId: string) => Promise<void>;
  onUndoAgentLog: (logId: string) => Promise<void>;
  onUndoAgentGroup: (proposalGroupId: string) => Promise<void>;
}

const REVERSIBLE_TYPES = new Set([
  "create",
  "update",
  "archive",
  "unarchive",
  "add_dep",
  "remove_dep",
]);

export function AuditUndoView({
  userLogs,
  agentLogs,
  onUndoUserLog,
  onUndoAgentLog,
  onUndoAgentGroup,
}: AuditUndoViewProps) {
  const [tab, setTab] = useState<"user" | "agent">("user");

  return (
    <div className="rounded-xl border border-slate-200 bg-white">
      <div className="border-b border-slate-200 px-4 pt-3">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Audit Logs &amp; Scoped Reversible Undo
            </h2>
            <p className="text-xs text-slate-500">
              Split user and agent audit logs (ADR-0001). Hard deletes are irreversible.
            </p>
          </div>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setTab("user")}
            className={`border-b-2 px-3 pb-2 text-sm font-medium ${
              tab === "user"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            User Action Logs ({userLogs.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("agent")}
            className={`border-b-2 px-3 pb-2 text-sm font-medium ${
              tab === "agent"
                ? "border-indigo-600 text-indigo-600"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            Agent Action Logs ({agentLogs.length})
          </button>
        </div>
      </div>

      {tab === "user" ? (
        userLogs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No user actions recorded yet.
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {userLogs.map((log) => {
              const canUndo = log.undone_at === null && REVERSIBLE_TYPES.has(log.action_type);
              return (
                <li
                  key={log.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-800">
                        {log.action_type}
                      </span>
                      <span className="text-xs font-medium text-indigo-700">
                        {log.target_entity_type}
                      </span>
                      <span className="font-medium text-slate-900">
                        {log.target_title ?? log.target_entity_id}
                      </span>
                      {log.batch_id && (
                        <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] text-indigo-700">
                          atomic batch
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {log.created_at}
                      {log.after_version !== null ? ` • v${log.after_version}` : ""}
                    </p>
                  </div>

                  <div>
                    {log.undone_at !== null ? (
                      <span className="rounded bg-slate-100 px-2.5 py-1 text-xs text-slate-500">
                        Undone
                      </span>
                    ) : log.action_type === "delete" ? (
                      <span className="rounded bg-red-50 px-2.5 py-1 text-xs text-red-700">
                        Irreversible
                      </span>
                    ) : canUndo ? (
                      <button
                        type="button"
                        onClick={() => void onUndoUserLog(log.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Undo
                      </button>
                    ) : (
                      <span className="text-xs text-slate-400">—</span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )
      ) : agentLogs.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500">
          No AI agent actions recorded yet.
        </div>
      ) : (
        <ul className="divide-y divide-slate-100">
          {agentLogs.map((log) => {
            const canUndo =
              log.approval_status === "executed" &&
              log.undone_at === null &&
              REVERSIBLE_TYPES.has(log.action_type);
            return (
              <li
                key={log.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-800">
                      {log.tool_name}
                    </span>
                    <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
                      {log.risk_level}
                    </span>
                    <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] font-medium text-indigo-700">
                      {log.approval_status}
                    </span>
                    <span className="font-medium text-slate-900">
                      {log.target_title ?? log.target_entity_id ?? log.target_entity_type}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {log.created_at} • group {log.proposal_group_id.slice(0, 8)}
                    {log.error_message ? ` • Error: ${log.error_message}` : ""}
                  </p>
                </div>

                <div className="flex items-center gap-1.5">
                  {log.undone_at !== null ? (
                    <span className="rounded bg-slate-100 px-2.5 py-1 text-xs text-slate-500">
                      Undone
                    </span>
                  ) : canUndo ? (
                    <>
                      <button
                        type="button"
                        onClick={() => void onUndoAgentLog(log.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Undo
                      </button>
                      <button
                        type="button"
                        onClick={() => void onUndoAgentGroup(log.proposal_group_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                      >
                        Undo Group
                      </button>
                    </>
                  ) : (
                    <span className="text-xs text-slate-400">—</span>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
