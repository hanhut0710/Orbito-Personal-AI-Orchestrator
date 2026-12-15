import { useState } from "react";
import { KeyRound, RefreshCw, Save, ShieldCheck, Trash2 } from "lucide-react";

import type {
  ApprovalMode,
  LlmHealth,
  UserPreferences,
  UserPreferencesUpdate,
} from "../api/types";

const ALLOWED_GEMINI_MODELS = [
  { id: "gemini-3.5-flash-lite", label: "gemini-3.5-flash-lite (Default — Fast & Lightweight)" },
  { id: "gemini-3.5-flash", label: "gemini-3.5-flash (Higher Reasoning)" },
] as const;

type AllowedGeminiModel = (typeof ALLOWED_GEMINI_MODELS)[number]["id"];

function normalizeAllowedModel(model: string | undefined): AllowedGeminiModel {
  return model === "gemini-3.5-flash" ? "gemini-3.5-flash" : "gemini-3.5-flash-lite";
}

interface PreferencesViewProps {
  preferences: UserPreferences | null;
  llmHealth: LlmHealth | null;
  testingLlm: boolean;
  onSave: (payload: UserPreferencesUpdate) => Promise<void>;
  onSaveApiKey: (apiKey: string) => Promise<void>;
  onDeleteApiKey: () => Promise<void>;
  onTestConnection: () => Promise<void>;
}

export function PreferencesView({
  preferences,
  llmHealth,
  testingLlm,
  onSave,
  onSaveApiKey,
  onDeleteApiKey,
  onTestConnection,
}: PreferencesViewProps) {
  const [llmBaseUrl, setLlmBaseUrl] = useState(
    preferences?.llm_base_url ?? "https://generativelanguage.googleapis.com/v1beta",
  );
  const [llmModel, setLlmModel] = useState<AllowedGeminiModel>(
    normalizeAllowedModel(preferences?.llm_model),
  );
  const [timezone, setTimezone] = useState(preferences?.timezone ?? "UTC");
  const [workDayStart, setWorkDayStart] = useState(preferences?.work_day_start ?? "09:00");
  const [workDayEnd, setWorkDayEnd] = useState(preferences?.work_day_end ?? "18:00");
  const [approvalMode, setApprovalMode] = useState<ApprovalMode>(
    preferences?.default_approval_mode ?? "always_ask",
  );
  const [saving, setSaving] = useState(false);

  const [apiKeyInput, setApiKeyInput] = useState("");
  const [keyBusy, setKeyBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      await onSave({
        llm_base_url: llmBaseUrl.trim(),
        llm_model: llmModel.trim(),
        timezone: timezone.trim(),
        work_day_start: workDayStart,
        work_day_end: workDayEnd,
        default_approval_mode: approvalMode,
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveKey(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleaned = apiKeyInput.trim();
    if (!cleaned) return;
    setKeyBusy(true);
    try {
      await onSaveApiKey(cleaned);
      setApiKeyInput("");
    } finally {
      setKeyBusy(false);
    }
  }

  async function handleDeleteKey() {
    setKeyBusy(true);
    try {
      await onDeleteApiKey();
      setApiKeyInput("");
    } finally {
      setKeyBusy(false);
    }
  }

  return (
    <div className="max-w-2xl space-y-5">
      {/* Section 1: Google Gemini API Key (Windows Credential Manager) */}
      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <KeyRound className="h-4 w-4 text-indigo-600" />
              Google Gemini API Key (BYOK)
            </h2>
            <p className="text-xs text-slate-500">
              Stored exclusively in Windows Credential Manager (never in SQLite or logs, ADR-0005).
            </p>
          </div>

          <button
            type="button"
            disabled={testingLlm}
            onClick={() => void onTestConnection()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${testingLlm ? "animate-spin" : ""}`} />
            {testingLlm ? "Testing..." : "Test Connection"}
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-700">Credential Status:</span>
            {preferences?.llm_api_key_configured ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 font-medium text-emerald-800">
                <ShieldCheck className="h-3.5 w-3.5" />
                Stored in Windows Credential Manager ({preferences.llm_api_key_masked})
              </span>
            ) : (
              <span className="rounded-full bg-amber-100 px-2.5 py-0.5 font-medium text-amber-800">
                Not configured
              </span>
            )}
          </div>

          {llmHealth && (
            <span
              className={`rounded-full px-2.5 py-0.5 font-medium ${llmHealth.online
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-amber-100 text-amber-800"
                }`}
            >
              {llmHealth.online ? `Online • ${llmHealth.configured_model}` : "Offline / Unverified"}
            </span>
          )}
        </div>

        {llmHealth && !llmHealth.online && llmHealth.error && (
          <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            {llmHealth.error}
          </p>
        )}

        <form onSubmit={handleSaveKey} className="flex flex-wrap gap-2">
          <input
            type="password"
            aria-label="Gemini API Key"
            autoComplete="off"
            spellCheck={false}
            placeholder={
              preferences?.llm_api_key_configured
                ? "Enter a new Gemini API key to replace the stored key..."
                : "Paste your Google AI Studio Gemini API key (AIza...)..."
            }
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
            className="min-w-[240px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={keyBusy || !apiKeyInput.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-40"
          >
            <Save className="h-4 w-4" />
            Save Key
          </button>
          {preferences?.llm_api_key_configured && (
            <button
              type="button"
              disabled={keyBusy}
              onClick={() => void handleDeleteKey()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-medium text-red-700 hover:bg-red-100 disabled:opacity-40"
            >
              <Trash2 className="h-4 w-4" />
              Remove Key
            </button>
          )}
        </form>

        <div className="rounded-lg border border-indigo-100 bg-indigo-50/60 px-3.5 py-2.5 text-xs text-indigo-950">
          <span className="font-semibold">Privacy Disclosure:</span> All goals, projects, tasks,
          memories, and audit logs stay 100% local in SQLite and work fully offline. When you run
          the AI Agent, Orbito transmits relevant conversation messages, workspace task context, and
          active memories to Google&apos;s Gemini API using your own API key.
        </div>
      </section>

      {/* Section 2: General & LLM Model Preferences */}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-5"
      >
        <div>
          <h2 className="text-base font-semibold text-slate-900">Workspace &amp; LLM Settings</h2>
          <p className="text-xs text-slate-500">
            Non-secret settings stored in singleton local SQLite preferences (ADR-0001 &amp;
            ADR-0005).
          </p>
        </div>

        <div>
          <label
            htmlFor="pref-llm-model"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Gemini Model
          </label>
          <select
            id="pref-llm-model"
            aria-label="Gemini Model"
            value={llmModel}
            onChange={(e) => setLlmModel(e.target.value as AllowedGeminiModel)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            {ALLOWED_GEMINI_MODELS.map((model) => (
              <option key={model.id} value={model.id}>
                {model.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="pref-llm-base-url"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Gemini API Base URL
          </label>
          <input
            id="pref-llm-base-url"
            type="text"
            value={llmBaseUrl}
            onChange={(e) => setLlmBaseUrl(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label
            htmlFor="pref-timezone"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            Timezone (IANA, e.g. Asia/Ho_Chi_Minh, UTC)
          </label>
          <input
            id="pref-timezone"
            type="text"
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label
              htmlFor="pref-work-start"
              className="mb-1 block text-xs font-medium text-slate-700"
            >
              Work Day Start (HH:MM)
            </label>
            <input
              id="pref-work-start"
              type="text"
              value={workDayStart}
              onChange={(e) => setWorkDayStart(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="pref-work-end"
              className="mb-1 block text-xs font-medium text-slate-700"
            >
              Work Day End (HH:MM)
            </label>
            <input
              id="pref-work-end"
              type="text"
              value={workDayEnd}
              onChange={(e) => setWorkDayEnd(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label
            htmlFor="pref-approval-mode"
            className="mb-1 block text-xs font-medium text-slate-700"
          >
            AI Agent Tier 1 Approval Policy (ADR-0004)
          </label>
          <select
            id="pref-approval-mode"
            value={approvalMode}
            onChange={(e) => setApprovalMode(e.target.value as ApprovalMode)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="always_ask">Always Ask Approval (Recommended Default)</option>
            <option value="auto_tier1">
              Auto-Approve Tier 1 Single Writes (Memories stay HITL)
            </option>
          </select>
        </div>

        <div className="pt-2">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Save className="h-4 w-4" />
            {saving ? "Saving..." : "Save Preferences"}
          </button>
        </div>
      </form>
    </div>
  );
}
