import { useState } from "react";
import { Save } from "lucide-react";

import type { ApprovalMode, UserPreferences, UserPreferencesUpdate } from "../api/types";

interface PreferencesViewProps {
  preferences: UserPreferences | null;
  onSave: (payload: UserPreferencesUpdate) => Promise<void>;
}

export function PreferencesView({ preferences, onSave }: PreferencesViewProps) {
  const [ollamaBaseUrl, setOllamaBaseUrl] = useState(
    preferences?.ollama_base_url ?? "http://127.0.0.1:11434",
  );
  const [ollamaModel, setOllamaModel] = useState(preferences?.ollama_model ?? "qwen2.5:7b");
  const [timezone, setTimezone] = useState(preferences?.timezone ?? "UTC");
  const [workDayStart, setWorkDayStart] = useState(preferences?.work_day_start ?? "09:00");
  const [workDayEnd, setWorkDayEnd] = useState(preferences?.work_day_end ?? "18:00");
  const [approvalMode, setApprovalMode] = useState<ApprovalMode>(
    preferences?.default_approval_mode ?? "always_ask",
  );
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      await onSave({
        ollama_base_url: ollamaBaseUrl.trim(),
        ollama_model: ollamaModel.trim(),
        timezone: timezone.trim(),
        work_day_start: workDayStart,
        work_day_end: workDayEnd,
        default_approval_mode: approvalMode,
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="max-w-xl space-y-4 rounded-xl border border-slate-200 bg-white p-5"
    >
      <div>
        <h2 className="text-base font-semibold text-slate-900">User Preferences</h2>
        <p className="text-xs text-slate-500">
          Stored in singleton local SQLite settings (ADR-0001).
        </p>
      </div>

      <div>
        <label className="mb-1 block text-xs font-medium text-slate-700">Ollama Base URL</label>
        <input
          type="text"
          value={ollamaBaseUrl}
          onChange={(e) => setOllamaBaseUrl(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      <div>
        <label className="mb-1 block text-xs font-medium text-slate-700">Ollama Model</label>
        <input
          type="text"
          value={ollamaModel}
          onChange={(e) => setOllamaModel(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      <div>
        <label className="mb-1 block text-xs font-medium text-slate-700">Timezone</label>
        <input
          type="text"
          value={timezone}
          onChange={(e) => setTimezone(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">
            Work Day Start (HH:MM)
          </label>
          <input
            type="text"
            value={workDayStart}
            onChange={(e) => setWorkDayStart(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">
            Work Day End (HH:MM)
          </label>
          <input
            type="text"
            value={workDayEnd}
            onChange={(e) => setWorkDayEnd(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
      </div>

      <div>
        <label className="mb-1 block text-xs font-medium text-slate-700">
          AI Agent Tier 1 Approval Policy (ADR-0004)
        </label>
        <select
          value={approvalMode}
          onChange={(e) => setApprovalMode(e.target.value as ApprovalMode)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="always_ask">Always Ask Approval (Recommended Default)</option>
          <option value="auto_tier1">Auto-Approve Tier 1 Single Writes (Memories stay HITL)</option>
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
  );
}
