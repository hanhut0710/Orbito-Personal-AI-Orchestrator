import { useMemo, useState } from "react";
import { Layers, RotateCcw } from "lucide-react";

import type { AgentActionLog, UserActionLog } from "../api/types";
import {
  formatShortTimestamp,
  getFriendlyActionTypeLabel,
  getFriendlyApprovalStatusLabel,
  getFriendlyEntityTypeLabel,
  getFriendlyRiskLabel,
  getFriendlyToolLabel,
} from "../utils/friendlyLabels";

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

interface AgentProposalGroup {
  groupId: string;
  createdAt: string;
  logs: AgentActionLog[];
  undoableCount: number;
}

export function AuditUndoView({
  userLogs,
  agentLogs,
  onUndoUserLog,
  onUndoAgentLog,
  onUndoAgentGroup,
}: AuditUndoViewProps) {
  const [tab, setTab] = useState<"user" | "agent">("user");

  const agentGroups = useMemo<AgentProposalGroup[]>(() => {
    const groupsMap = new Map<string, AgentProposalGroup>();
    for (const log of agentLogs) {
      let group = groupsMap.get(log.proposal_group_id);
      if (!group) {
        group = {
          groupId: log.proposal_group_id,
          createdAt: log.created_at,
          logs: [],
          undoableCount: 0,
        };
        groupsMap.set(log.proposal_group_id, group);
      }
      group.logs.push(log);
      const canUndo =
        log.approval_status === "executed" &&
        log.undone_at === null &&
        REVERSIBLE_TYPES.has(log.action_type);
      if (canUndo) {
        group.undoableCount += 1;
      }
    }
    return Array.from(groupsMap.values());
  }, [agentLogs]);

  return (
    <div className="rounded-xl border border-slate-200 bg-white">
      <div className="border-b border-slate-200 px-4 pt-3">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Nhật ký thao tác &amp; Hoàn tác an toàn
            </h2>
            <p className="text-xs text-slate-500">
              Tách biệt lịch sử thao tác của bạn và Trợ lý AI. Thao tác xóa vĩnh viễn không thể hoàn
              tác.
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
            Thao tác của bạn ({userLogs.length})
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
            Thao tác của Trợ lý AI ({agentLogs.length})
          </button>
        </div>
      </div>

      {tab === "user" ? (
        userLogs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            Chưa có thao tác thủ công nào được ghi nhận.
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
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-800">
                        {getFriendlyActionTypeLabel(log.action_type)}
                      </span>
                      <span className="text-xs font-medium text-indigo-700">
                        {getFriendlyEntityTypeLabel(log.target_entity_type)}
                      </span>
                      <span className="break-words font-medium text-slate-900">
                        {log.target_title ?? log.target_entity_id}
                      </span>
                      {log.batch_id && (
                        <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] text-indigo-700">
                          theo lô đồng bộ
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {formatShortTimestamp(log.created_at)}
                    </p>
                  </div>

                  <div className="shrink-0">
                    {log.undone_at !== null ? (
                      <span className="rounded bg-slate-100 px-2.5 py-1 text-xs text-slate-500">
                        Đã hoàn tác
                      </span>
                    ) : log.action_type === "delete" ? (
                      <span className="rounded bg-red-50 px-2.5 py-1 text-xs text-red-700">
                        Không thể hoàn tác
                      </span>
                    ) : canUndo ? (
                      <button
                        type="button"
                        onClick={() => void onUndoUserLog(log.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Hoàn tác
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
      ) : agentGroups.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500">
          Chưa có thao tác nào từ Trợ lý AI.
        </div>
      ) : (
        <div className="space-y-3 p-4">
          {agentGroups.map((group) => (
            <section
              key={group.groupId}
              aria-label={`Nhóm đề xuất ${group.groupId.slice(0, 8)}`}
              className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50/50"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <Layers className="h-4 w-4 text-indigo-600" />
                  <span className="font-semibold text-slate-800">
                    Nhóm đề xuất ({group.logs.length} thao tác)
                  </span>
                  <span className="text-slate-500">{formatShortTimestamp(group.createdAt)}</span>
                </div>

                {group.undoableCount > 0 && (
                  <button
                    type="button"
                    onClick={() => void onUndoAgentGroup(group.groupId)}
                    className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Hoàn tác cả nhóm
                  </button>
                )}
              </div>

              <ul className="divide-y divide-slate-100">
                {group.logs.map((log) => {
                  const canUndo =
                    log.approval_status === "executed" &&
                    log.undone_at === null &&
                    REVERSIBLE_TYPES.has(log.action_type);

                  const statusClass =
                    log.approval_status === "executed"
                      ? "bg-emerald-50 text-emerald-700"
                      : log.approval_status === "awaiting_approval"
                        ? "bg-amber-100 text-amber-800"
                        : log.approval_status === "failed"
                          ? "bg-red-50 text-red-700"
                          : "bg-slate-100 text-slate-600";

                  return (
                    <li
                      key={log.id}
                      className="flex flex-wrap items-center justify-between gap-3 bg-white/80 px-4 py-2.5 text-sm"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="rounded bg-indigo-50 px-2 py-0.5 text-xs font-semibold text-indigo-800">
                            {getFriendlyToolLabel(log.tool_name)}
                          </span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${
                              log.risk_level === "tier2"
                                ? "bg-amber-100 text-amber-800"
                                : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {getFriendlyRiskLabel(log.risk_level)}
                          </span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${statusClass}`}
                          >
                            {getFriendlyApprovalStatusLabel(log.approval_status)}
                          </span>
                          <span className="break-words font-medium text-slate-900">
                            {log.target_title ?? getFriendlyEntityTypeLabel(log.target_entity_type)}
                          </span>
                        </div>
                        {log.error_message && (
                          <p className="mt-1 break-words text-xs text-red-700">
                            Lý do: {log.error_message}
                          </p>
                        )}
                      </div>

                      <div className="shrink-0">
                        {log.undone_at !== null ? (
                          <span className="rounded bg-slate-100 px-2.5 py-1 text-xs text-slate-500">
                            Đã hoàn tác
                          </span>
                        ) : canUndo ? (
                          <button
                            type="button"
                            onClick={() => void onUndoAgentLog(log.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Hoàn tác
                          </button>
                        ) : (
                          <span className="text-xs text-slate-400">—</span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
