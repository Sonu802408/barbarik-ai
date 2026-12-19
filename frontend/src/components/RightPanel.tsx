import React, { useState } from "react";
import {
  Activity,
  Bot,
  Box,
  CalendarClock,
  Cpu,
  FolderOpen,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";
import { formatCategoryLabel } from "../lib/constants";
import type {
  AIProviderStatus,
  ProjectDetail,
  ProjectHistoryEntry,
  ProjectStatus,
} from "../types";
import { StatusBadge } from "./StatusBadge";

interface RightPanelProps {
  activeProject: ProjectDetail | null;
  recentActivity: ProjectHistoryEntry[];
  aiStatus: AIProviderStatus | null;
  onUpdateStatus: (projectId: string, status: ProjectStatus) => Promise<void>;
  onAddComponent: (
    projectId: string,
    payload: { name: string; part_number?: string; subsystem: string; quantity: number; notes: string }
  ) => Promise<void>;
  onRemoveComponent: (projectId: string, componentId: string) => Promise<void>;
  onOpenProjectWorkspace: () => void;
}

export const RightPanel: React.FC<RightPanelProps> = ({
  activeProject,
  recentActivity,
  aiStatus,
  onUpdateStatus,
  onAddComponent,
  onRemoveComponent,
  onOpenProjectWorkspace,
}) => {
  const [showAddComp, setShowAddComp] = useState(false);
  const [compName, setCompName] = useState("");
  const [compSubsystem, setCompSubsystem] = useState("compute");
  const [compQty, setCompQty] = useState(1);
  const [savingComp, setSavingComp] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const handleCreateComponent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject || !compName.trim()) return;
    setSavingComp(true);
    try {
      await onAddComponent(activeProject.id, {
        name: compName.trim(),
        subsystem: compSubsystem.trim() || "general",
        quantity: compQty,
        notes: "",
      });
      setCompName("");
      setCompQty(1);
      setShowAddComp(false);
    } finally {
      setSavingComp(false);
    }
  };

  const handleStatusChange = async (newStatus: ProjectStatus) => {
    if (!activeProject || newStatus === activeProject.status) return;
    setUpdatingStatus(true);
    try {
      await onUpdateStatus(activeProject.id, newStatus);
    } finally {
      setUpdatingStatus(false);
    }
  };

  const activityItems = activeProject ? activeProject.history : recentActivity;

  return (
    <aside className="flex h-full w-80 shrink-0 flex-col border-l border-slate-800/80 bg-obsidian-900/95">
      <div className="border-b border-slate-800/80 px-4 py-3.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-gold-300">
            Engineering Telemetry
          </span>
          <span className="rounded bg-obsidian-800 px-2 py-0.5 font-mono text-[10px] text-slate-400">
            STEP 7
          </span>
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-3.5">
        {/* 1. Project Information */}
        <section className="panel-surface rounded-xl p-3.5">
          <div className="mb-2.5 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
              <Box className="h-3.5 w-3.5 text-electric-400" />
              Project Information
            </h3>
            {activeProject && (
              <button
                type="button"
                onClick={onOpenProjectWorkspace}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-electric-300 hover:text-electric-200"
              >
                <FolderOpen className="h-3 w-3" />
                Open
              </button>
            )}
          </div>

          {activeProject ? (
            <div className="space-y-2 text-xs">
              <div>
                <p className="font-semibold text-white">{activeProject.name}</p>
                <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-400">
                  {activeProject.description || "No engineering brief provided."}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1 text-[11px]">
                <div className="rounded-lg bg-obsidian-950/90 p-2 border border-slate-800/70">
                  <span className="block text-[10px] text-slate-500">Category</span>
                  <span className="font-medium text-slate-200">
                    {formatCategoryLabel(activeProject.category)}
                  </span>
                </div>
                <div className="rounded-lg bg-obsidian-950/90 p-2 border border-slate-800/70">
                  <span className="block text-[10px] text-slate-500">Artifacts</span>
                  <span className="font-mono font-medium text-slate-200">
                    {activeProject.file_count} files
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-1.5 pt-1 text-[10px] text-slate-500 font-mono">
                <CalendarClock className="h-3 w-3" />
                Updated {new Date(activeProject.updated_at).toLocaleString()}
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-400">
              No project selected. Choose a project from{" "}
              <span className="text-slate-200">My Projects</span> or create a new one to inspect
              live specifications.
            </p>
          )}
        </section>

        {/* 2. Current Development Status */}
        <section className="panel-surface rounded-xl p-3.5">
          <div className="mb-2.5 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
              <Activity className="h-3.5 w-3.5 text-gold-400" />
              Development Status
            </h3>
            {activeProject && <StatusBadge status={activeProject.status} />}
          </div>

          {activeProject ? (
            <div className="space-y-2">
              <label className="block text-[10px] uppercase tracking-wider text-slate-500">
                Lifecycle Stage
              </label>
              <div className="flex items-center gap-2">
                <select
                  value={activeProject.status}
                  disabled={updatingStatus}
                  onChange={(e) => handleStatusChange(e.target.value as ProjectStatus)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
                >
                  <option value="concept">Concept</option>
                  <option value="architecture">Architecture</option>
                  <option value="prototyping">Prototyping</option>
                  <option value="validation">Validation</option>
                  <option value="manufacturing_ready">Manufacturing Ready</option>
                  <option value="archived">Archived</option>
                </select>
                {updatingStatus && <Loader2 className="h-4 w-4 animate-spin text-electric-400" />}
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-400">
              Lifecycle tracking activates when a project is open.
            </p>
          )}
        </section>

        {/* 3. Selected Components */}
        <section className="panel-surface rounded-xl p-3.5">
          <div className="mb-2.5 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
              <Cpu className="h-3.5 w-3.5 text-electric-400" />
              Selected Components
              {activeProject && (
                <span className="rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                  {activeProject.components.length}
                </span>
              )}
            </h3>
            {activeProject && (
              <button
                type="button"
                onClick={() => setShowAddComp((v) => !v)}
                className="inline-flex items-center gap-1 rounded-md border border-electric-500/30 bg-electric-500/10 px-2 py-0.5 text-[11px] font-medium text-electric-300 hover:bg-electric-500/20"
              >
                <Plus className="h-3 w-3" />
                Add
              </button>
            )}
          </div>

          {activeProject && showAddComp && (
            <form
              onSubmit={handleCreateComponent}
              className="mb-3 space-y-2 rounded-lg border border-slate-800 bg-obsidian-950 p-2.5"
            >
              <input
                type="text"
                required
                placeholder="Component (e.g. ESP32-S3, LiPo 450mAh)"
                value={compName}
                onChange={(e) => setCompName(e.target.value)}
                className="w-full rounded border border-slate-800 bg-obsidian-900 px-2 py-1 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
              />
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Subsystem"
                  value={compSubsystem}
                  onChange={(e) => setCompSubsystem(e.target.value)}
                  className="w-2/3 rounded border border-slate-800 bg-obsidian-900 px-2 py-1 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
                />
                <input
                  type="number"
                  min={1}
                  max={9999}
                  value={compQty}
                  onChange={(e) => setCompQty(Math.max(1, Number(e.target.value) || 1))}
                  className="w-1/3 rounded border border-slate-800 bg-obsidian-900 px-2 py-1 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
                />
              </div>
              <div className="flex justify-end gap-1.5">
                <button
                  type="button"
                  onClick={() => setShowAddComp(false)}
                  className="rounded px-2 py-1 text-[11px] text-slate-400 hover:text-slate-200"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingComp}
                  className="rounded bg-electric-500 px-2.5 py-1 text-[11px] font-semibold text-obsidian-950 hover:bg-electric-400 disabled:opacity-60"
                >
                  {savingComp ? "Saving..." : "Save"}
                </button>
              </div>
            </form>
          )}

          {activeProject ? (
            activeProject.components.length > 0 ? (
              <ul className="space-y-1.5">
                {activeProject.components.map((comp) => (
                  <li
                    key={comp.id}
                    className="flex items-start justify-between gap-2 rounded-lg border border-slate-800/80 bg-obsidian-950/80 px-2.5 py-2 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="truncate font-medium text-slate-200">{comp.name}</p>
                      <p className="font-mono text-[10px] text-slate-500">
                        {comp.subsystem} · qty {comp.quantity}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => onRemoveComponent(activeProject.id, comp.id)}
                      title="Remove component"
                      className="rounded p-1 text-slate-500 hover:bg-rose-500/10 hover:text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-slate-400">
                No components attached yet. Add candidate parts for this gadget.
              </p>
            )
          ) : (
            <p className="text-xs text-slate-400">
              Select a project to manage subsystem components.
            </p>
          )}
        </section>

        {/* 4. AI Activity Panel */}
        <section className="panel-surface rounded-xl p-3.5">
          <div className="mb-2.5 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
              <Bot className="h-3.5 w-3.5 text-gold-400" />
              AI & Engineering Activity
            </h3>
            <span
              className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                aiStatus?.configured
                  ? "bg-emerald-500/10 text-emerald-300 border border-emerald-500/30"
                  : "bg-slate-800 text-slate-400"
              }`}
            >
              {aiStatus?.configured ? aiStatus.active_provider : "AI Stand-by"}
            </span>
          </div>

          {activityItems.length > 0 ? (
            <ul className="space-y-2">
              {activityItems.slice(0, 6).map((item) => (
                <li
                  key={item.id}
                  className="rounded-lg border border-slate-800/70 bg-obsidian-950/70 p-2 text-[11px]"
                >
                  <p className="text-slate-200">{item.summary}</p>
                  <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-slate-500">
                    <span>{item.module_name}</span>
                    <span>{new Date(item.created_at).toLocaleTimeString()}</span>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-slate-400">
              No recorded engineering events yet. Create a project or attach artifacts to start
              logging telemetry.
            </p>
          )}
        </section>
      </div>
    </aside>
  );
};
