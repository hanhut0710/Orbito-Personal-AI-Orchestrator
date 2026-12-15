import { useEffect, useRef, useState } from "react";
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

import { OrbitoApiClient, OrbitoApiError } from "../api/client";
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

interface AgentViewProps {
  client: OrbitoApiClient;
  conversations: Conversation[];
  agentLogs: AgentActionLog[];
  goals: Goal[];
  projects: Project[];
  llmHealth: LlmHealth | null;
  testingLlm: boolean;
  onRefreshLlmHealth: () => Promise<void>;
  onOpenPreferences: () => void;
  onWorkspaceMutated: () => Promise<void>;
}

export function AgentView({
  client,
  conversations,
  agentLogs,
  goals,
  projects,
  llmHealth,
  testingLlm,
  onRefreshLlmHealth,
  onOpenPreferences,
  onWorkspaceMutated,
}: AgentViewProps) {
  const [selectedConvId, setSelectedConvId] = useState<string>(conversations[0]?.id ?? "");
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [activeRun, setActiveRun] = useState<AgentRunState | null>(null);
  const [selectedProposalIds, setSelectedProposalIds] = useState<Set<string>>(new Set());
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [streamedText, setStreamedText] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  // New conversation form
  const [newTitle, setNewTitle] = useState("");
  const [scopeKind, setScopeKind] = useState<"global" | "goal" | "project">("global");
  const [scopeId, setScopeId] = useState("");

  // Prompt input
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  // Keep selected conversation valid when conversations list changes.
  useEffect(() => {
    if (!selectedConvId && conversations.length > 0) {
      setSelectedConvId(conversations[0]!.id);
    } else if (
      selectedConvId &&
      conversations.length > 0 &&
      !conversations.some((c) => c.id === selectedConvId)
    ) {
      setSelectedConvId(conversations[0]!.id);
    }
  }, [conversations, selectedConvId]);

  const activeConversation = conversations.find((c) => c.id === selectedConvId) ?? null;

  // Load messages + restore any persisted awaiting_approval run for the selected conversation.
  useEffect(() => {
    if (!selectedConvId) {
      setMessages([]);
      setActiveRun(null);
      return;
    }
    let cancelled = false;
    setError(null);
    client
      .listConversationMessages(selectedConvId)
      .then((msgs) => {
        if (!cancelled) setMessages(msgs);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load conversation messages.");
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

  async function handleCreateConversation(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!newTitle.trim()) return;
    setError(null);
    try {
      const created = await client.createConversation({
        title: newTitle.trim(),
        goal_id: scopeKind === "goal" && scopeId ? scopeId : null,
        project_id: scopeKind === "project" && scopeId ? scopeId : null,
      });
      setNewTitle("");
      setScopeId("");
      setScopeKind("global");
      setSelectedConvId(created.id);
      await onWorkspaceMutated();
    } catch (err: unknown) {
      setError(err instanceof OrbitoApiError ? err.message : "Failed to create conversation.");
    }
  }

  async function handleDeleteConversation(convId: string) {
    setError(null);
    try {
      await client.deleteConversation(convId);
      if (selectedConvId === convId) setSelectedConvId("");
      await onWorkspaceMutated();
    } catch (err: unknown) {
      setError(err instanceof OrbitoApiError ? err.message : "Failed to delete conversation.");
    }
  }

  async function handleSendPrompt(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedConvId || !prompt.trim() || busy) return;
    const textToSend = prompt.trim();
    setPrompt("");
    setError(null);
    setStreamedText("");
    setLiveStatus("Starting agent run...");
    setBusy(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const started = await client.startAgentRun(selectedConvId, textToSend);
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
          if (evt.event === "tool_started") {
            setLiveStatus(`Running tool: ${String(evt.data.tool_name ?? "")}`);
          } else if (evt.event === "status_changed") {
            setLiveStatus(`Status: ${String(evt.data.status ?? "")}`);
          } else if (evt.event === "token_delta") {
            setStreamedText((prev) => prev + String(evt.data.delta ?? ""));
          } else if (evt.event === "approval_required") {
            setLiveStatus("Waiting for your approval...");
          } else if (evt.event === "run_failed") {
            setError(String(evt.data.error ?? "Agent run failed."));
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
      const updatedMessages = await client.listConversationMessages(selectedConvId);
      setMessages(updatedMessages);
      await onWorkspaceMutated();
    } catch (err: unknown) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        setError(err instanceof Error ? err.message : "Agent run failed.");
      }
    } finally {
      abortRef.current = null;
      setBusy(false);
      setLiveStatus(null);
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
      setError(err instanceof OrbitoApiError ? err.message : "Failed to submit decision.");
    } finally {
      setBusy(false);
    }
  }

  const pendingProposals =
    activeRun?.status === "awaiting_approval"
      ? activeRun.proposals.filter((p) => p.approval_status === "awaiting_approval")
      : [];

  return (
    <div className="grid gap-4 lg:grid-cols-12">
      {/* Left: Conversations List */}
      <div className="space-y-4 lg:col-span-4">
        <form
          onSubmit={handleCreateConversation}
          className="space-y-2 rounded-xl border border-slate-200 bg-white p-4"
        >
          <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-800">
            <MessageSquarePlus className="h-4 w-4 text-indigo-600" />
            New Conversation
          </h3>
          <input
            type="text"
            placeholder="Conversation title..."
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm"
          />
          <div className="flex gap-2">
            <select
              aria-label="Conversation scope type"
              value={scopeKind}
              onChange={(e) => {
                setScopeKind(e.target.value as "global" | "goal" | "project");
                setScopeId("");
              }}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
            >
              <option value="global">Global</option>
              <option value="project">Project</option>
              <option value="goal">Goal</option>
            </select>
            {scopeKind === "project" && (
              <select
                aria-label="Scope project"
                value={scopeId}
                onChange={(e) => setScopeId(e.target.value)}
                className="flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              >
                <option value="">Select project...</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            )}
            {scopeKind === "goal" && (
              <select
                aria-label="Scope goal"
                value={scopeId}
                onChange={(e) => setScopeId(e.target.value)}
                className="flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              >
                <option value="">Select goal...</option>
                {goals.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.title}
                  </option>
                ))}
              </select>
            )}
            <button
              type="submit"
              disabled={!newTitle.trim()}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
            >
              Create
            </button>
          </div>
        </form>

        <div className="rounded-xl border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-600">
            Conversations ({conversations.length})
          </div>
          {conversations.length === 0 ? (
            <p className="p-4 text-xs text-slate-500">Create a conversation to start.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {conversations.map((conv) => (
                <li
                  key={conv.id}
                  className={`flex items-center justify-between gap-2 px-3 py-2.5 ${
                    conv.id === selectedConvId ? "bg-indigo-50" : "hover:bg-slate-50"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedConvId(conv.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <p className="truncate text-sm font-medium text-slate-900">{conv.title}</p>
                    {conv.summary && (
                      <p className="truncate text-xs text-slate-500">{conv.summary}</p>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteConversation(conv.id)}
                    aria-label={`Delete conversation ${conv.title}`}
                    className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Right: Chat & Proposal Review Card */}
      <div className="flex flex-col space-y-4 lg:col-span-8">
        {/* Google Gemini API Status Bar (ADR-0005) */}
        <div className="space-y-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Bot className="h-4 w-4 text-indigo-600" />
              <span className="font-semibold text-slate-800">AI Engine (Google Gemini API):</span>
              {llmHealth?.online ? (
                <span className="rounded-full bg-emerald-100 px-2 py-0.5 font-medium text-emerald-800">
                  Online • {llmHealth.configured_model}
                </span>
              ) : llmHealth && !llmHealth.api_key_configured ? (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-800">
                  API Key Not Configured
                </span>
              ) : (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-800">
                  Offline / Unavailable (manual workspace still active)
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              {llmHealth && !llmHealth.api_key_configured && (
                <button
                  type="button"
                  onClick={onOpenPreferences}
                  className="rounded-md bg-indigo-50 px-2.5 py-1 font-medium text-indigo-700 hover:bg-indigo-100"
                >
                  Configure API Key
                </button>
              )}
              <button
                type="button"
                disabled={testingLlm}
                onClick={() => void onRefreshLlmHealth()}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-3 w-3 ${testingLlm ? "animate-spin" : ""}`} />
                {testingLlm ? "Testing..." : "Test Connection"}
              </button>
            </div>
          </div>
          {llmHealth && !llmHealth.online && llmHealth.error && (
            <p className="text-amber-800">{llmHealth.error}</p>
          )}
          <p className="text-[11px] text-slate-500">
            Privacy notice: Running the AI Agent sends relevant conversation, task context, and
            active memories to Google Gemini API using your BYOK key. Local SQLite manual workspace
            remains 100% offline.
          </p>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        )}

        {activeConversation?.summary && (
          <div className="rounded-xl border border-indigo-100 bg-indigo-50/50 px-4 py-2.5 text-xs text-indigo-900">
            <span className="font-semibold">Cross-Thread Summary: </span>
            {activeConversation.summary}
          </div>
        )}

        {/* Messages Timeline */}
        <div className="min-h-[260px] flex-1 space-y-3 rounded-xl border border-slate-200 bg-white p-4">
          {!activeConversation ? (
            <p className="text-sm text-slate-500">Select or create a conversation on the left.</p>
          ) : messages.length === 0 && !streamedText ? (
            <p className="text-sm text-slate-500">
              Ask Orbito to break down a project, schedule tasks, or check blockers.
            </p>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`rounded-lg px-3.5 py-2.5 text-sm whitespace-pre-wrap ${
                  msg.role === "user"
                    ? "ml-8 bg-indigo-600 text-white"
                    : "mr-8 border border-slate-200 bg-slate-50 text-slate-900"
                }`}
              >
                <p className="mb-1 text-[11px] font-semibold uppercase opacity-70">{msg.role}</p>
                {msg.content}
              </div>
            ))
          )}

          {liveStatus && (
            <div className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs text-indigo-800">
              {liveStatus}
              {streamedText && <p className="mt-1 text-slate-800">{streamedText}</p>}
            </div>
          )}
        </div>

        {/* Proposal Review Card (G-A: Toggle Checklist + Approve Selected / All / Reject) */}
        {pendingProposals.length > 0 && (
          <section
            aria-label="Proposal Review Card"
            className="rounded-xl border border-amber-300 bg-amber-50/50 p-4 shadow-xs"
          >
            <div className="mb-3 flex items-center gap-2">
              <ShieldAlert className="h-5 w-5 text-amber-700" />
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Approval Required ({pendingProposals.length} proposed action
                  {pendingProposals.length > 1 ? "s" : ""})
                </h3>
                <p className="text-xs text-slate-600">
                  Review and toggle individual actions before Orbito mutates your local SQLite data.
                </p>
              </div>
            </div>

            <ul className="mb-4 space-y-2">
              {pendingProposals.map((item) => {
                const checked = selectedProposalIds.has(item.id);
                return (
                  <li
                    key={item.id}
                    className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-white p-3"
                  >
                    <button
                      type="button"
                      onClick={() => toggleProposal(item.id)}
                      aria-label={`Toggle proposal ${item.target_title ?? item.tool_name}`}
                      className="mt-0.5 text-indigo-600"
                    >
                      {checked ? (
                        <CheckSquare className="h-4 w-4" />
                      ) : (
                        <Square className="h-4 w-4 text-slate-400" />
                      )}
                    </button>
                    <div className="min-w-0 flex-1 text-xs">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono font-semibold text-slate-800">
                          {item.tool_name}
                        </span>
                        <span className="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-800">
                          {item.risk_level}
                        </span>
                        <span className="font-medium text-slate-900">
                          {item.target_title ?? item.target_entity_type}
                        </span>
                      </div>
                      <pre className="mt-1 overflow-x-auto rounded bg-slate-50 p-1.5 font-mono text-[11px] text-slate-600">
                        {item.request_payload_json}
                      </pre>
                    </div>
                  </li>
                );
              })}
            </ul>

            <div className="flex flex-wrap justify-end gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleDecision("reject_all")}
                className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-40"
              >
                <X className="h-3.5 w-3.5" />
                Reject All
              </button>
              <button
                type="button"
                disabled={busy || selectedProposalIds.size === 0}
                onClick={() => void handleDecision("approve_selected")}
                className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-40"
              >
                <Check className="h-3.5 w-3.5" />
                Approve Selected ({selectedProposalIds.size})
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleDecision("approve_all")}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-40"
              >
                <Check className="h-3.5 w-3.5" />
                Approve All
              </button>
            </div>
          </section>
        )}

        {/* Prompt Bar */}
        <form
          onSubmit={handleSendPrompt}
          className="flex gap-2 rounded-xl border border-slate-200 bg-white p-3"
        >
          <input
            type="text"
            disabled={!activeConversation || busy}
            placeholder={
              activeConversation
                ? "Ask Orbito to plan milestones, schedule tasks, or review blockers..."
                : "Create or select a conversation first..."
            }
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
          />
          {busy ? (
            <button
              type="button"
              onClick={() => void handleCancelRun()}
              className="inline-flex items-center gap-1 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
            >
              <StopCircle className="h-4 w-4" />
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!activeConversation || !prompt.trim()}
              className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
              Send
            </button>
          )}
        </form>
      </div>
    </div>
  );
}
