import React, { useEffect, useState } from "react";
import { Brain, Edit3, Loader2, Plus, Search, Sparkles, Trash2, X } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { MemoryType, ProjectMemory } from "../types";

const MEMORY_TYPE_OPTIONS: Array<{ value: MemoryType; label: string }> = [
  { value: "gadget_idea", label: "Gadget Idea" },
  { value: "requirement", label: "Requirement" },
  { value: "component_selection", label: "Selected Component" },
  { value: "design_decision", label: "Design Decision" },
  { value: "budget_constraint", label: "Budget Constraint" },
  { value: "technical_limitation", label: "Technical Limitation" },
  { value: "preferred_technology", label: "Preferred Technology" },
  { value: "discussion_insight", label: "Discussion Insight" },
  { value: "progress_milestone", label: "Progress Milestone" },
  { value: "unresolved_problem", label: "Unresolved Problem" },
];

interface MemoryDrawerProps {
  open: boolean;
  projectId: string | null;
  projectName?: string;
  prefillContent?: string;
  sourceConversationId?: string;
  sourceMessageId?: string;
  onClose: () => void;
  onMemoriesChanged?: () => void;
}

export const MemoryDrawer: React.FC<MemoryDrawerProps> = ({
  open,
  projectId,
  projectName,
  prefillContent = "",
  sourceConversationId,
  sourceMessageId,
  onClose,
  onMemoriesChanged,
}) => {
  const [memories, setMemories] = useState<ProjectMemory[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [error, setError] = useState<string | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [memType, setMemType] = useState<MemoryType>("design_decision");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [importance, setImportance] = useState(4);
  const [tagsText, setTagsText] = useState("");
  const [saving, setSaving] = useState(false);
  const [extracting, setExtracting] = useState(false);

  const loadMemories = async () => {
    if (!projectId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listProjectMemories(projectId, {
        memory_type: typeFilter === "all" ? undefined : typeFilter,
        search: search.trim() || undefined,
      });
      setMemories(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load project memories.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open || !projectId) return;
    const timer = setTimeout(() => {
      loadMemories();
    }, 220);
    return () => clearTimeout(timer);
  }, [open, projectId, typeFilter, search]);

  useEffect(() => {
    if (open && prefillContent) {
      setShowForm(true);
      setEditingId(null);
      setTitle(prefillContent.split("\n")[0].slice(0, 80));
      setContent(prefillContent);
    }
  }, [open, prefillContent]);

  if (!open) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projectId) return;
    setSaving(true);
    setError(null);
    const tags = tagsText
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    try {
      if (editingId) {
        await api.updateProjectMemory(projectId, editingId, {
          memory_type: memType,
          title: title.trim(),
          content: content.trim(),
          importance,
          tags,
        });
      } else {
        await api.createProjectMemory(projectId, {
          memory_type: memType,
          title: title.trim(),
          content: content.trim(),
          importance,
          tags,
          source_conversation_id: sourceConversationId,
          source_message_id: sourceMessageId,
        });
      }
      setShowForm(false);
      setEditingId(null);
      setTitle("");
      setContent("");
      setTagsText("");
      await loadMemories();
      onMemoriesChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save memory.");
    } finally {
      setSaving(false);
    }
  };

  const handleExtractAI = async () => {
    if (!projectId || !content.trim()) return;
    setExtracting(true);
    setError(null);
    try {
      await api.extractProjectMemories(projectId, {
        text: content.trim(),
        source_conversation_id: sourceConversationId,
        source_message_id: sourceMessageId,
        auto_save: true,
      });
      setShowForm(false);
      setTitle("");
      setContent("");
      await loadMemories();
      onMemoriesChanged?.();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "AI memory extraction requires a configured AI provider."
      );
    } finally {
      setExtracting(false);
    }
  };

  const handleDelete = async (memoryId: string) => {
    if (!projectId) return;
    try {
      await api.deleteProjectMemory(projectId, memoryId);
      await loadMemories();
      onMemoriesChanged?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete memory.");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-lg flex-col border-l border-slate-800 bg-obsidian-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Brain className="h-5 w-5 text-gold-400" />
            <div>
              <h2 className="text-sm font-bold text-white">Long-Term Project Memory</h2>
              <p className="text-[11px] text-slate-400">
                {projectId
                  ? `Isolated vault for "${projectName || projectId}"`
                  : "Select a project to store isolated engineering memory"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {!projectId ? (
          <div className="p-6 text-xs text-slate-400">
            Long-term memories are strictly isolated per project. Open a project from{" "}
            <span className="text-slate-200">My Projects</span> to save or search project memories.
          </div>
        ) : (
          <div className="flex flex-1 flex-col overflow-hidden p-4 space-y-3">
            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-200">
                {error}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && loadMemories()}
                  placeholder="Search project memories..."
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                />
              </div>
              <select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-electric-500 focus:outline-none"
              >
                <option value="all">All Types</option>
                {MEMORY_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => {
                  setEditingId(null);
                  setTitle("");
                  setContent("");
                  setShowForm((s) => !s);
                }}
                className="inline-flex items-center gap-1 rounded-lg bg-gold-500 px-3 py-1.5 text-xs font-semibold text-obsidian-950 hover:bg-gold-400"
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </button>
            </div>

            {showForm && (
              <form
                onSubmit={handleSave}
                className="space-y-2.5 rounded-xl border border-gold-500/30 bg-obsidian-950 p-3 text-xs"
              >
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={memType}
                    onChange={(e) => setMemType(e.target.value as MemoryType)}
                    className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-xs text-slate-100"
                  >
                    {MEMORY_TYPE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                  <select
                    value={importance}
                    onChange={(e) => setImportance(Number(e.target.value))}
                    className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-xs text-slate-100"
                  >
                    <option value={5}>Priority 5 (Critical)</option>
                    <option value={4}>Priority 4 (High)</option>
                    <option value={3}>Priority 3 (Standard)</option>
                    <option value={2}>Priority 2 (Low)</option>
                    <option value={1}>Priority 1 (Note)</option>
                  </select>
                </div>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Memory title (e.g. Target 7-day battery life)"
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500"
                />
                <textarea
                  rows={3}
                  required
                  value={content}
                  onChange={(e) => setContent(e.target.value)}
                  placeholder="Key engineering decision, constraint, or insight..."
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500"
                />
                <input
                  type="text"
                  value={tagsText}
                  onChange={(e) => setTagsText(e.target.value)}
                  placeholder="Tags (comma-separated, e.g. power, ble, thermal)"
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500"
                />
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <button
                    type="button"
                    disabled={extracting || content.trim().length < 10}
                    onClick={handleExtractAI}
                    className="inline-flex items-center gap-1 rounded-lg border border-electric-500/40 bg-electric-500/10 px-2.5 py-1 text-[11px] font-medium text-electric-300 hover:bg-electric-500/20 disabled:opacity-50"
                  >
                    {extracting ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Sparkles className="h-3 w-3" />
                    )}
                    AI Distill & Save
                  </button>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setShowForm(false)}
                      className="rounded-lg px-2.5 py-1 text-slate-400 hover:text-white"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={saving}
                      className="rounded-lg bg-gold-500 px-3 py-1 font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
                    >
                      {saving ? "Saving..." : editingId ? "Update" : "Save Memory"}
                    </button>
                  </div>
                </div>
              </form>
            )}

            <div className="flex-1 space-y-2 overflow-y-auto pr-1">
              {loading ? (
                <div className="py-8 text-center text-xs text-slate-400">
                  Loading project memories...
                </div>
              ) : memories.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
                  No saved memories for this project yet. Save key requirements, components, or
                  decisions to keep the AI Brain aligned across sessions.
                </div>
              ) : (
                memories.map((mem) => (
                  <div
                    key={mem.id}
                    className="rounded-xl border border-slate-800/80 bg-obsidian-950/90 p-3 text-xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[10px] text-gold-300">
                          {mem.memory_type} · P{mem.importance}
                        </span>
                        <h3 className="mt-1.5 font-semibold text-white">{mem.title}</h3>
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(mem.id);
                            setMemType(mem.memory_type);
                            setTitle(mem.title);
                            setContent(mem.content);
                            setImportance(mem.importance);
                            setTagsText(mem.tags_json.join(", "));
                            setShowForm(true);
                          }}
                          className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(mem.id)}
                          className="rounded p-1 text-slate-400 hover:bg-rose-500/10 hover:text-rose-300"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                    <p className="mt-1 whitespace-pre-wrap text-[11px] leading-relaxed text-slate-300">
                      {mem.content}
                    </p>
                    {mem.tags_json.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {mem.tags_json.map((tag) => (
                          <span
                            key={tag}
                            className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-electric-300"
                          >
                            #{tag}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
