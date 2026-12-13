import { useState } from "react";
import { Archive, Brain, Check, Plus, Search, X } from "lucide-react";

import type { Memory, MemoryType, Project } from "../api/types";

interface MemoriesViewProps {
  pendingMemories: Memory[];
  activeMemories: Memory[];
  projects: Project[];
  onCreateMemory: (payload: {
    content: string;
    memory_type: MemoryType;
    project_id: string | null;
  }) => Promise<void>;
  onApprove: (memoryId: string) => Promise<void>;
  onReject: (memoryId: string) => Promise<void>;
  onArchive: (memoryId: string) => Promise<void>;
  onSearch: (query: string, projectId: string) => Promise<void>;
}

export function MemoriesView({
  pendingMemories,
  activeMemories,
  projects,
  onCreateMemory,
  onApprove,
  onReject,
  onArchive,
  onSearch,
}: MemoriesViewProps) {
  const [content, setContent] = useState("");
  const [memoryType, setMemoryType] = useState<MemoryType>("fact");
  const [projectId, setProjectId] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchProjectId, setSearchProjectId] = useState("");

  const projectById = new Map(projects.map((p) => [p.id, p.title]));

  return (
    <div className="space-y-6">
      {/* Human-in-the-Loop Pending Review Queue */}
      <section className="rounded-xl border border-amber-200 bg-amber-50/40 p-4">
        <div className="mb-3 flex items-center gap-2">
          <Brain className="h-4 w-4 text-amber-700" />
          <h3 className="text-sm font-semibold text-slate-900">
            Pending Human Review ({pendingMemories.length})
          </h3>
        </div>
        {pendingMemories.length === 0 ? (
          <p className="text-xs text-slate-500">
            No agent-proposed memories awaiting review.
          </p>
        ) : (
          <ul className="space-y-2">
            {pendingMemories.map((mem) => (
              <li
                key={mem.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-white px-3 py-2.5"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm text-slate-900">{mem.content}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {mem.memory_type} •{" "}
                    {mem.project_id ? projectById.get(mem.project_id) ?? mem.project_id : "Global"}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => void onApprove(mem.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                  >
                    <Check className="h-3.5 w-3.5" />
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => void onReject(mem.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100"
                  >
                    <X className="h-3.5 w-3.5" />
                    Reject
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Add Direct User Memory */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!content.trim()) return;
          void onCreateMemory({
            content: content.trim(),
            memory_type: memoryType,
            project_id: projectId || null,
          }).then(() => setContent(""));
        }}
        className="rounded-xl border border-slate-200 bg-white p-4"
      >
        <h3 className="mb-2 text-sm font-semibold text-slate-800">Add Active Memory</h3>
        <div className="flex flex-col gap-2 md:flex-row">
          <input
            type="text"
            placeholder="e.g., Prefer deep work blocks before 11:00..."
            value={content}
            onChange={(e) => setContent(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <select
            value={memoryType}
            onChange={(e) => setMemoryType(e.target.value as MemoryType)}
            className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
          >
            <option value="fact">fact</option>
            <option value="preference">preference</option>
            <option value="constraint">constraint</option>
            <option value="project_note">project_note</option>
          </select>
          <select
            value={projectId}
            onChange={(e) => setProjectId(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
          >
            <option value="">Global Memory</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" /> Save
          </button>
        </div>
      </form>

      {/* Active Memories + SQLite FTS5 Search */}
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void onSearch(searchQuery, searchProjectId);
          }}
          className="mb-4 flex flex-col gap-2 md:flex-row"
        >
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search active memories via SQLite FTS5..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm"
            />
          </div>
          <select
            value={searchProjectId}
            onChange={(e) => setSearchProjectId(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
          >
            <option value="">All Scopes</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title} + Global
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
          >
            Search
          </button>
        </form>

        {activeMemories.length === 0 ? (
          <p className="text-xs text-slate-500">No active memories found.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {activeMemories.map((mem) => (
              <li key={mem.id} className="flex items-center justify-between gap-2 py-2.5">
                <div>
                  <p className="text-sm text-slate-900">{mem.content}</p>
                  <p className="text-xs text-slate-500">
                    {mem.memory_type} •{" "}
                    {mem.project_id ? projectById.get(mem.project_id) ?? mem.project_id : "Global"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void onArchive(mem.id)}
                  className="rounded border border-slate-200 p-1.5 text-slate-500 hover:bg-amber-50 hover:text-amber-700"
                  aria-label="Archive memory"
                >
                  <Archive className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
