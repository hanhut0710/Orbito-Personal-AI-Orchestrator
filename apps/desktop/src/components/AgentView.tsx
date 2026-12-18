import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bot,
  Check,
  CheckSquare,
  MessageSquarePlus,
  RefreshCw,
  Send,
  ShieldAlert,
  Square,
  StopCircle,
  Trash2,
  X,
} from "lucide-react";

import { OrbitoApiClient } from "../api/client";
import type {
  AgentActionLog,
  AgentDecisionKind,
  AgentRunState,
  Conversation,
  ConversationMessage,
  Goal,
  LlmHealth,
  Project,
} from "../api/types";
import {
  formatProposalDetails,
  getFriendlyErrorMessage,
  getFriendlyLiveStatus,
  getFriendlyRiskLabel,
  getFriendlyToolLabel,
} from "../utils/friendlyLabels";
import { MarkdownMessage } from "./MarkdownMessage";

interface AgentViewProps {
  client: OrbitoApiClient;
  conversations: Conversation[];
  agentLogs: AgentActionLog[];
  pendingApprovalsByConv: Record<string, number>;
  selectedConvId: string;
  onSelectConvId: (convId: string) => void;
  goals: Goal[];
  projects: Project[];
  llmHealth: LlmHealth | null;
  testingLlm: boolean;
  onRefreshLlmHealth: () => Promise<void>;
  onOpenPreferences: () => void;
  onWorkspaceMutated: () => Promise<void>;
}

const MAX_COMPOSER_HEIGHT_PX = 144;

export function AgentView({
  client,
  conversations,
  agentLogs,
  pendingApprovalsByConv,
  selectedConvId,
  onSelectConvId,
  goals,
  projects,
  llmHealth,
  testingLlm,
  onRefreshLlmHealth,
  onOpenPreferences,
  onWorkspaceMutated,
}: AgentViewProps) {
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [activeRun, setActiveRun] = useState<AgentRunState | null>(null);
  const [selectedProposalIds, setSelectedProposalIds] = useState<Set<string>>(new Set());
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [streamedText, setStreamedText] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  // Zero-friction new conversation scope selector
  const [scopeKind, setScopeKind] = useState<"global" | "goal" | "project">("global");
  const [scopeId, setScopeId] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  // Multi-line composer state
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const messagesContainerRef = useRef<HTMLDivElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const isNearBottomRef = useRef(true);

  const scrollToBottom = useCallback((behavior: ScrollBehavior = "smooth") => {
    const sentinel = messagesEndRef.current;
    if (sentinel && typeof sentinel.scrollIntoView === "function") {
      sentinel.scrollIntoView({ behavior, block: "end" });
    }
  }, []);

  // Keep selected conversation valid when conversations list changes.
  useEffect(() => {
    if (!selectedConvId && conversations.length > 0) {
      onSelectConvId(conversations[0]!.id);
    } else if (
      selectedConvId &&
      conversations.length > 0 &&
      !conversations.some((c) => c.id === selectedConvId)
    ) {
      onSelectConvId(conversations[0]!.id);
    }
  }, [conversations, selectedConvId, onSelectConvId]);

  const activeConversation = conversations.find((c) => c.id === selectedConvId) ?? null;

  const getScopeBadge = useCallback(
    (conv: Conversation): { label: string; className: string } => {
      if (conv.project_id) {
        const proj = projects.find((p) => p.id === conv.project_id);
        return {
          label: `Dự án: ${proj?.title ?? "Không xác định"}`,
          className: "bg-indigo-50 text-indigo-700 border border-indigo-200",
        };
      }
      if (conv.goal_id) {
        const goal = goals.find((g) => g.id === conv.goal_id);
        return {
          label: `Mục tiêu: ${goal?.title ?? "Không xác định"}`,
          className: "bg-emerald-50 text-emerald-700 border border-emerald-200",
        };
      }
      return {
        label: "Toàn cục",
        className: "bg-slate-100 text-slate-600 border border-slate-200",
      };
    },
    [goals, projects],
  );

  // Auto-grow textarea height smoothly as the user types multi-line prompts.
  useEffect(() => {
    const el = composerRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_COMPOSER_HEIGHT_PX)}px`;
  }, [prompt]);

  // Load messages + restore any persisted awaiting_approval run for the selected conversation.
  useEffect(() => {
    if (!selectedConvId) {
      setMessages([]);
      setActiveRun(null);
      return;
    }
    let cancelled = false;
    setError(null);
    isNearBottomRef.current = true;
    client
      .listConversationMessages(selectedConvId)
      .then((msgs) => {
        if (!cancelled) setMessages(msgs);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(getFriendlyErrorMessage(err, "Không thể tải lịch sử hội thoại."));
        }
      });

    // Restore pending proposal card across reloads from persisted agent_action_logs (ADR-0004).
    const pendingLog = agentLogs.find(
      (log) =>
        log.conversation_id === selectedConvId && log.approval_status === "awaiting_approval",
    );
    if (pendingLog) {
      client
        .getAgentRun(pendingLog.run_id)
        .then((runState) => {
          if (!cancelled) {
            setActiveRun(runState);
            setSelectedProposalIds(
              new Set(
                runState.proposals
                  .filter((p) => p.approval_status === "awaiting_approval")
                  .map((p) => p.id),
              ),
            );
          }
        })
        .catch(() => {
          /* ignore if run already resolved */
        });
    } else {
      setActiveRun(null);
    }

    return () => {
      cancelled = true;
    };
  }, [client, selectedConvId, agentLogs]);

  // Auto-scroll to bottom when messages or live streamed text update (if user hasn't scrolled up).
  useEffect(() => {
    if (isNearBottomRef.current) {
      scrollToBottom("auto");
    }
  }, [messages, streamedText, liveStatus, scrollToBottom]);

  function handleMessagesScroll() {
    const el = messagesContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    isNearBottomRef.current = distanceFromBottom < 80;
  }

  async function handleCreateConversation(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (scopeKind === "project" && !scopeId) return;
    if (scopeKind === "goal" && !scopeId) return;
    setError(null);
    try {
      const created = await client.createConversation({
        goal_id: scopeKind === "goal" ? scopeId : null,
        project_id: scopeKind === "project" ? scopeId : null,
      });
      setScopeId("");
      setScopeKind("global");
      onSelectConvId(created.id);
      await onWorkspaceMutated();
    } catch (err: unknown) {
      setError(getFriendlyErrorMessage(err, "Không thể tạo hội thoại mới."));
    }
  }

  async function handleDeleteConversation(convId: string) {
    setError(null);
    setConfirmDeleteId(null);
    try {
      await client.deleteConversation(convId);
      if (selectedConvId === convId) onSelectConvId("");
      await onWorkspaceMutated();
    } catch (err: unknown) {
      setError(getFriendlyErrorMessage(err, "Không thể xóa hội thoại."));
    }
  }

  const pendingProposals =
    activeRun?.status === "awaiting_approval"
      ? activeRun.proposals.filter((p) => p.approval_status === "awaiting_approval")
      : [];

  async function submitPrompt() {
    if (!selectedConvId || !prompt.trim() || busy || pendingProposals.length > 0) return;
    const textToSend = prompt.trim();
    const optimisticId = `optimistic-${Date.now()}`;
    const optimisticMessage: ConversationMessage = {
      id: optimisticId,
      conversation_id: selectedConvId,
      role: "user",
      content: textToSend,
      proposal_group_id: null,
      created_at: new Date().toISOString(),
    };

    setPrompt("");
    setError(null);
    setStreamedText("");
    setLiveStatus("Đang khởi chạy Trợ lý AI...");
    setBusy(true);
    isNearBottomRef.current = true;
    setMessages((prev) => [...prev, optimisticMessage]);

    const controller = new AbortController();
    abortRef.current = controller;

    let runStarted = false;
    try {
      const started = await client.startAgentRun(selectedConvId, textToSend);
      runStarted = true;
      setActiveRun({
        run_id: started.run_id,
        conversation_id: selectedConvId,
        status: started.status,
        proposal_group_id: null,
        assistant_message: null,
        proposals: [],
        error: null,
      });

      await client.streamAgentRunEvents(
        started.run_id,
        (evt) => {
          if (
            evt.event === "tool_started" ||
            evt.event === "status_changed" ||
            evt.event === "approval_required"
          ) {
            setLiveStatus(getFriendlyLiveStatus(evt.event, evt.data));
          } else if (evt.event === "token_delta") {
            setStreamedText((prev) => prev + String(evt.data.delta ?? ""));
          } else if (evt.event === "run_failed") {
            setError(
              typeof evt.data.error === "string" && evt.data.error.trim()
                ? evt.data.error
                : "Trợ lý AI gặp sự cố khi xử lý yêu cầu.",
            );
          }
        },
        controller.signal,
      );

      const finalState = await client.getAgentRun(started.run_id);
      setActiveRun(finalState);
      if (finalState.status === "awaiting_approval") {
        setSelectedProposalIds(
          new Set(
            finalState.proposals
              .filter((p) => p.approval_status === "awaiting_approval")
              .map((p) => p.id),
          ),
        );
      }
      // Only show top error banner if the run itself failed (completed fallbacks are already in chat).
      if (finalState.status === "failed" && finalState.error) {
        setError(finalState.error);
      }

      const updatedMessages = await client.listConversationMessages(selectedConvId);
      setMessages(updatedMessages);
      await onWorkspaceMutated();
    } catch (err: unknown) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        if (!runStarted) {
          setMessages((prev) => prev.filter((m) => m.id !== optimisticId));
          setPrompt(textToSend);
        }
        setError(getFriendlyErrorMessage(err, "Không thể gửi yêu cầu tới Trợ lý AI."));
      }
    } finally {
      abortRef.current = null;
      setBusy(false);
      setLiveStatus(null);
      setStreamedText("");
    }
  }

  function handleSendPromptForm(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitPrompt();
  }

  function handleComposerKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submitPrompt();
    }
  }

  async function handleCancelRun() {
    if (!activeRun) return;
    abortRef.current?.abort();
    try {
      const cancelled = await client.cancelAgentRun(activeRun.run_id);
      setActiveRun(cancelled);
    } catch {
      /* ignore if already finished */
    }
  }

  function toggleProposal(logId: string) {
    setSelectedProposalIds((prev) => {
      const next = new Set(prev);
      if (next.has(logId)) next.delete(logId);
      else next.add(logId);
      return next;
    });
  }

  async function handleDecision(decision: AgentDecisionKind) {
    if (!activeRun || !selectedConvId) return;
    setError(null);
    setBusy(true);
    try {
      const selected =
        decision === "approve_selected" ? Array.from(selectedProposalIds) : [];
      const updated = await client.submitAgentDecision(activeRun.run_id, decision, selected);
      setActiveRun(updated);
      const updatedMessages = await client.listConversationMessages(selectedConvId);
      setMessages(updatedMessages);
      await onWorkspaceMutated();
    } catch (err: unknown) {
      setError(getFriendlyErrorMessage(err, "Không thể gửi quyết định duyệt đề xuất."));
    } finally {
      setBusy(false);
    }
  }

  const canCreateConversation =
    scopeKind === "global" ||
    (scopeKind === "project" && Boolean(scopeId)) ||
    (scopeKind === "goal" && Boolean(scopeId));

  const activeScopeBadge = activeConversation ? getScopeBadge(activeConversation) : null;

  return (
    <div className="grid h-[calc(100vh-8.5rem)] min-h-[520px] gap-4 overflow-hidden lg:grid-cols-12">
      {/* Left: Zero-Friction Conversation Creation & List */}
      <div className="flex min-h-0 min-w-0 flex-col gap-3 overflow-hidden lg:col-span-4">
        <form
          onSubmit={handleCreateConversation}
          className="shrink-0 space-y-2 rounded-xl border border-slate-200 bg-white p-3.5"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-800">
              <MessageSquarePlus className="h-4 w-4 text-indigo-600" />
              Hội thoại
            </h3>
            <span className="text-[11px] text-slate-500">Tự động đặt tên sau câu đầu</span>
          </div>

          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Phạm vi hội thoại"
              value={scopeKind}
              onChange={(e) => {
                const nextKind = e.target.value as "global" | "goal" | "project";
                setScopeKind(nextKind);
                if (nextKind === "project") {
                  setScopeId(projects[0]?.id ?? "");
                } else if (nextKind === "goal") {
                  setScopeId(goals[0]?.id ?? "");
                } else {
                  setScopeId("");
                }
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
            >
              <option value="global">Toàn cục</option>
              <option value="project">Dự án</option>
              <option value="goal">Mục tiêu</option>
            </select>

            {scopeKind === "project" && (
              <select
                aria-label="Chọn dự án"
                value={scopeId}
                onChange={(e) => setScopeId(e.target.value)}
                className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-700"
              >
                {projects.length === 0 ? (
                  <option value="">Chưa có dự án</option>
                ) : (
                  projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title}
                    </option>
                  ))
                )}
              </select>
            )}

            {scopeKind === "goal" && (
              <select
                aria-label="Chọn mục tiêu"
                value={scopeId}
                onChange={(e) => setScopeId(e.target.value)}
                className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-700"
              >
                {goals.length === 0 ? (
                  <option value="">Chưa có mục tiêu</option>
                ) : (
                  goals.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.title}
                    </option>
                  ))
                )}
              </select>
            )}
          </div>

          <button
            type="submit"
            disabled={!canCreateConversation}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-40"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />+ Hội thoại mới
          </button>
        </form>

        <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="shrink-0 border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-600">
            Danh sách hội thoại ({conversations.length})
          </div>
          {conversations.length === 0 ? (
            <p className="p-4 text-xs text-slate-500">
              Bấm &ldquo;+ Hội thoại mới&rdquo; để bắt đầu trò chuyện cùng Orbito.
            </p>
          ) : (
            <ul className="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
              {conversations.map((conv) => {
                const badge = getScopeBadge(conv);
                const pendingCount = pendingApprovalsByConv[conv.id] ?? 0;
                const isConfirmingDelete = confirmDeleteId === conv.id;

                return (
                  <li
                    key={conv.id}
                    className={`px-3 py-2.5 transition-colors ${
                      conv.id === selectedConvId ? "bg-indigo-50" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          onSelectConvId(conv.id);
                          setConfirmDeleteId(null);
                        }}
                        className="min-w-0 flex-1 text-left"
                      >
                        <div className="flex items-center gap-1.5">
                          <p className="truncate text-sm font-medium text-slate-900">
                            {conv.title}
                          </p>
                          {pendingCount > 0 && (
                            <span className="shrink-0 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                              {pendingCount} chờ duyệt
                            </span>
                          )}
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-1.5">
                          <span
                            className={`max-w-full truncate rounded-full px-2 py-0.5 text-[10px] font-medium ${badge.className}`}
                          >
                            {badge.label}
                          </span>
                        </div>
                        {conv.summary && (
                          <p className="mt-1 truncate text-xs text-slate-500">{conv.summary}</p>
                        )}
                      </button>

                      {isConfirmingDelete ? (
                        <div className="flex shrink-0 items-center gap-1">
                          <button
                            type="button"
                            onClick={() => void handleDeleteConversation(conv.id)}
                            className="rounded bg-red-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-red-700"
                          >
                            Xóa
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                          >
                            Hủy
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(conv.id)}
                          aria-label={`Delete conversation ${conv.title}`}
                          className="shrink-0 rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      {/* Right: Chat Timeline, Proposal Review Card & Multi-line Composer */}
      <div className="flex min-h-0 min-w-0 flex-col gap-3 overflow-hidden lg:col-span-8">
        {/* Compact AI Engine Status & Active Conversation Scope Header */}
        <div className="shrink-0 space-y-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <Bot className="h-4 w-4 shrink-0 text-indigo-600" />
              {activeConversation ? (
                <>
                  <span className="max-w-[220px] truncate font-semibold text-slate-900">
                    {activeConversation.title}
                  </span>
                  {activeScopeBadge && (
                    <span
                      className={`max-w-[200px] truncate rounded-full px-2 py-0.5 text-[11px] font-medium ${activeScopeBadge.className}`}
                    >
                      {activeScopeBadge.label}
                    </span>
                  )}
                </>
              ) : (
                <span className="font-semibold text-slate-800">Trợ lý AI (Google Gemini)</span>
              )}

              {llmHealth?.online ? (
                <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-800">
                  Sẵn sàng • {llmHealth.configured_model}
                </span>
              ) : llmHealth && !llmHealth.api_key_configured ? (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                  Chưa nhập khóa API
                </span>
              ) : (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                  Tạm ngoại tuyến (công việc vẫn dùng bình thường)
                </span>
              )}
            </div>

            <div className="flex shrink-0 items-center gap-2">
              {llmHealth && !llmHealth.api_key_configured && (
                <button
                  type="button"
                  onClick={onOpenPreferences}
                  className="rounded-md bg-indigo-50 px-2.5 py-1 font-medium text-indigo-700 hover:bg-indigo-100"
                >
                  Cấu hình khóa API
                </button>
              )}
              <button
                type="button"
                disabled={testingLlm}
                onClick={() => void onRefreshLlmHealth()}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3 w-3 ${testingLlm ? "animate-spin" : ""}`} />
                {testingLlm ? "Đang kiểm tra..." : "Kiểm tra kết nối"}
              </button>
            </div>
          </div>

          {llmHealth && !llmHealth.online && llmHealth.error && (
            <p className="break-words text-amber-800">{llmHealth.error}</p>
          )}
          <p className="text-[11px] text-slate-500">
            Lưu ý quyền riêng tư: Khi trò chuyện, Orbito gửi ngữ cảnh công việc và ghi nhớ liên
            quan tới Google Gemini bằng khóa API của bạn. Dữ liệu SQLite nội bộ vẫn hoạt động ngoại
            tuyến 100%.
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="flex shrink-0 items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            <span className="min-w-0 flex-1 break-words">{error}</span>
            <button
              type="button"
              onClick={() => setError(null)}
              className="shrink-0 text-xs font-semibold underline"
            >
              Đóng
            </button>
          </div>
        )}

        {activeConversation?.summary && (
          <div className="shrink-0 rounded-xl border border-indigo-100 bg-indigo-50/50 px-3.5 py-2 text-xs text-indigo-900">
            <span className="font-semibold">Tóm tắt hội thoại: </span>
            <span className="break-words">{activeConversation.summary}</span>
          </div>
        )}

        {/* Messages Timeline (Independent Scroll + Overflow Protection + Markdown) */}
        <div
          ref={messagesContainerRef}
          onScroll={handleMessagesScroll}
          className="min-h-0 flex-1 space-y-3 overflow-x-hidden overflow-y-auto rounded-xl border border-slate-200 bg-white p-4"
        >
          {!activeConversation ? (
            <p className="text-sm text-slate-500">
              Chọn một hội thoại ở cột trái hoặc bấm &ldquo;+ Hội thoại mới&rdquo; để bắt đầu.
            </p>
          ) : messages.length === 0 && !streamedText && !liveStatus ? (
            <p className="text-sm text-slate-500">
              Hãy nhờ Orbito chia nhỏ dự án, lên lịch công việc theo ngày, hoặc kiểm tra các đầu
              việc đang bị chặn.
            </p>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`min-w-0 max-w-full overflow-x-hidden rounded-lg px-3.5 py-2.5 text-sm break-words [overflow-wrap:anywhere] ${
                  msg.role === "user"
                    ? "ml-8 bg-indigo-600 text-white"
                    : "mr-8 border border-slate-200 bg-slate-50 text-slate-900"
                }`}
              >
                <p className="mb-1 text-[11px] font-semibold uppercase opacity-75">
                  {msg.role === "user" ? "Bạn" : "Orbito"}
                </p>
                <MarkdownMessage
                  content={msg.content}
                  tone={msg.role === "user" ? "user" : "assistant"}
                />
              </div>
            ))
          )}

          {(liveStatus || streamedText) && (
            <div className="mr-8 min-w-0 max-w-full overflow-x-hidden rounded-lg border border-indigo-200 bg-indigo-50/70 px-3.5 py-2.5 text-sm text-slate-900 break-words [overflow-wrap:anywhere]">
              {liveStatus && (
                <p className="mb-1.5 text-xs font-medium text-indigo-800">{liveStatus}</p>
              )}
              {streamedText && <MarkdownMessage content={streamedText} tone="assistant" />}
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Proposal Review Card (G-A: Toggle Checklist + Friendly Vietnamese Labels) */}
        {pendingProposals.length > 0 && (
          <section
            aria-label="Proposal Review Card"
            className="flex max-h-72 shrink-0 flex-col overflow-hidden rounded-xl border border-amber-300 bg-amber-50/60 p-3.5 shadow-xs"
          >
            <div className="mb-2.5 flex shrink-0 items-center gap-2">
              <ShieldAlert className="h-5 w-5 shrink-0 text-amber-700" />
              <div className="min-w-0">
                <h3 className="text-sm font-semibold text-slate-900">
                  Cần bạn xác nhận ({pendingProposals.length} đề xuất)
                </h3>
                <p className="text-xs text-slate-600">
                  Chọn hoặc bỏ chọn từng mục trước khi Orbito cập nhật vào dữ liệu của bạn.
                </p>
              </div>
            </div>

            <ul className="mb-3 min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
              {pendingProposals.map((item) => {
                const checked = selectedProposalIds.has(item.id);
                const details = formatProposalDetails(item.request_payload_json);
                return (
                  <li
                    key={item.id}
                    className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-white p-2.5"
                  >
                    <button
                      type="button"
                      onClick={() => toggleProposal(item.id)}
                      aria-label={`Toggle proposal ${item.target_title ?? item.tool_name}`}
                      className="mt-0.5 shrink-0 text-indigo-600"
                    >
                      {checked ? (
                        <CheckSquare className="h-4 w-4" />
                      ) : (
                        <Square className="h-4 w-4 text-slate-400" />
                      )}
                    </button>
                    <div className="min-w-0 flex-1 text-xs">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-semibold text-indigo-800">
                          {getFriendlyToolLabel(item.tool_name)}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-medium ${
                            item.risk_level === "tier2"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {getFriendlyRiskLabel(item.risk_level)}
                        </span>
                        <span className="min-w-0 break-words font-medium text-slate-900">
                          {item.target_title ?? getFriendlyToolLabel(item.tool_name)}
                        </span>
                      </div>
                      {details.length > 0 && (
                        <ul className="mt-1 space-y-0.5 text-[11px] text-slate-600">
                          {details.map((line, idx) => (
                            <li key={idx} className="break-words [overflow-wrap:anywhere]">
                              • {line}
                            </li>
                          ))}
                        </ul>
                      )}
                      <details className="mt-1">
                        <summary className="cursor-pointer text-[11px] text-slate-500 hover:text-slate-700">
                          Xem chi tiết dữ liệu
                        </summary>
                        <pre className="mt-1 max-w-full overflow-x-auto rounded bg-slate-50 p-1.5 font-mono text-[11px] whitespace-pre-wrap break-all text-slate-600">
                          {item.request_payload_json}
                        </pre>
                      </details>
                    </div>
                  </li>
                );
              })}
            </ul>

            <div className="flex shrink-0 flex-wrap justify-end gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleDecision("reject_all")}
                className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-40"
              >
                <X className="h-3.5 w-3.5" />
                Từ chối tất cả
              </button>
              <button
                type="button"
                disabled={busy || selectedProposalIds.size === 0}
                onClick={() => void handleDecision("approve_selected")}
                className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-40"
              >
                <Check className="h-3.5 w-3.5" />
                Duyệt mục đã chọn ({selectedProposalIds.size})
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleDecision("approve_all")}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-40"
              >
                <Check className="h-3.5 w-3.5" />
                Duyệt tất cả
              </button>
            </div>
          </section>
        )}

        {/* Multi-line Auto-Growing Prompt Composer */}
        <form
          onSubmit={handleSendPromptForm}
          className="shrink-0 space-y-1.5 rounded-xl border border-slate-200 bg-white p-3"
        >
          {pendingProposals.length > 0 && (
            <p className="text-xs font-medium text-amber-800">
              Hãy duyệt hoặc từ chối {pendingProposals.length} đề xuất đang chờ ở trên trước khi
              gửi yêu cầu tiếp theo.
            </p>
          )}
          <div className="flex items-end gap-2">
            <textarea
              ref={composerRef}
              rows={1}
              disabled={!activeConversation || busy || pendingProposals.length > 0}
              placeholder={
                activeConversation
                  ? "Nhập yêu cầu cho Orbito... (Enter để gửi, Shift+Enter để xuống dòng)"
                  : "Hãy chọn hoặc tạo một hội thoại trước..."
              }
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleComposerKeyDown}
              className="max-h-36 min-h-[38px] min-w-0 flex-1 resize-none overflow-y-auto rounded-lg border border-slate-300 px-3 py-2 text-sm leading-5 disabled:bg-slate-100"
            />
            {busy ? (
              <button
                type="button"
                onClick={() => void handleCancelRun()}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
              >
                <StopCircle className="h-4 w-4" />
                Dừng
              </button>
            ) : (
              <button
                type="submit"
                disabled={!activeConversation || !prompt.trim() || pendingProposals.length > 0}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
              >
                <Send className="h-4 w-4" />
                Gửi
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
