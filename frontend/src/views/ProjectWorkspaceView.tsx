import React, { useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  FileCode2,
  GitCommit,
  History,
  Layers,
  Loader2,
  RotateCcw,
  Save,
  ShieldAlert,
  SkipForward,
  Trash2,
  Upload,
} from "lucide-react";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import { StatusBadge } from "../components/StatusBadge";
import { api, ApiError } from "../lib/api";
import { formatCategoryLabel, GADGET_CATEGORIES } from "../lib/constants";
import type {
  NavSectionId,
  ProjectDashboard,
  ProjectDetail,
  ProjectFileItem,
  ProjectStatus,
} from "../types";

interface ProjectWorkspaceViewProps {
  project: ProjectDetail;
  initialTab?: "overview" | "workflow" | "versions" | "vault" | "dossier";
  onBack: () => void;
  onNavigate?: (section: NavSectionId) => void;
  onSaveProject: (
    projectId: string,
    payload: Partial<{
      name: string;
      description: string;
      category: string;
      status: ProjectStatus;
      specifications_json: Record<string, unknown>;
    }>
  ) => Promise<void>;
  onRefreshProject: (projectId: string) => Promise<void>;
}

type WorkspaceTab = "overview" | "workflow" | "versions" | "vault" | "dossier";

const MODULE_ROUTE_MAP: Record<string, NavSectionId> = {
  projects: "project_workspace",
  ai_brain: "ai_chat",
  universal_gadget_engine: "gadget_engine",
  cad_engineering: "studio_3d",
  electronics_circuit: "electronics_studio",
  pcb_engineering: "pcb_design",
  simulation_testing: "simulation_lab",
  firmware_embedded: "firmware_lab",
  manufacturing_cost: "manufacturing_lab",
  ai_engineering_agents: "agents_lab",
  documentation_reporting: "documentation",
};

export const ProjectWorkspaceView: React.FC<ProjectWorkspaceViewProps> = ({
  project,
  initialTab = "overview",
  onBack,
  onNavigate,
  onSaveProject,
  onRefreshProject,
}) => {
  const [tab, setTab] = useState<WorkspaceTab>(initialTab);
  const [dashboard, setDashboard] = useState<ProjectDashboard | null>(null);

  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description);
  const [category, setCategory] = useState(project.category);
  const [status, setStatus] = useState<ProjectStatus>(project.status);
  const [specPower, setSpecPower] = useState(
    String((project.specifications_json?.power_target as string) || "")
  );
  const [specDimensions, setSpecDimensions] = useState(
    String((project.specifications_json?.target_dimensions as string) || "")
  );
  const [saving, setSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [files, setFiles] = useState<ProjectFileItem[]>([]);
  const [loadingFiles, setLoadingFiles] = useState(true);
  const [uploading, setUploading] = useState(false);

  const [cpLabel, setCpLabel] = useState("Milestone Checkpoint");
  const [compareCpA, setCompareCpA] = useState("");
  const [compareCpB, setCompareCpB] = useState("");

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  useEffect(() => {
    setName(project.name);
    setDescription(project.description);
    setCategory(project.category);
    setStatus(project.status);
    setSpecPower(String((project.specifications_json?.power_target as string) || ""));
    setSpecDimensions(String((project.specifications_json?.target_dimensions as string) || ""));
  }, [project]);

  const loadDashboardAndFiles = useCallback(async () => {
    setLoadingFiles(true);
    try {
      const [dash, fileRes] = await Promise.all([
        api.getProjectDashboard(project.id),
        api.listProjectFiles(project.id),
      ]);
      setDashboard(dash);
      setFiles(fileRes.items);
      if (dash.checkpoints.length >= 2) {
        setCompareCpA((prev) => prev || dash.checkpoints[0].id);
        setCompareCpB((prev) => prev || dash.checkpoints[1].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load project dashboard.");
    } finally {
      setLoadingFiles(false);
    }
  }, [project.id]);

  useEffect(() => {
    loadDashboardAndFiles();
  }, [loadDashboardAndFiles]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSaveSuccess(null);
    try {
      await onSaveProject(project.id, {
        name: name.trim(),
        description: description.trim(),
        category,
        status,
        specifications_json: {
          ...project.specifications_json,
          power_target: specPower.trim(),
          target_dimensions: specDimensions.trim(),
        },
      });
      await loadDashboardAndFiles();
      setSaveSuccess("Project saved to database.");
      setTimeout(() => setSaveSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save changes.");
    } finally {
      setSaving(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await api.uploadProjectFile(project.id, file);
      await loadDashboardAndFiles();
      await onRefreshProject(project.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "File upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleDeleteFile = async (fileId: string) => {
    setError(null);
    try {
      await api.deleteProjectFile(project.id, fileId);
      await loadDashboardAndFiles();
      await onRefreshProject(project.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete file.");
    }
  };

  const handleExportBundle = async () => {
    try {
      const bundle = await api.exportProjectBundle(project.id);
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${project.name.toLowerCase().replace(/[^a-z0-9]+/g, "_")}_backup.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  };

  const cpA = dashboard?.checkpoints.find((c) => c.id === compareCpA);
  const cpB = dashboard?.checkpoints.find((c) => c.id === compareCpB);

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {/* Header */}
      <div className="panel-surface gold-accent-border rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onBack}
              className="rounded-lg border border-slate-800 bg-obsidian-950 p-2 text-slate-300 hover:bg-obsidian-800"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-xl font-bold text-white">{project.name}</h1>
                <StatusBadge status={project.status} />
              </div>
              <p className="font-mono text-[11px] text-slate-400">
                {formatCategoryLabel(project.category)} · Created{" "}
                {new Date(project.created_at).toLocaleDateString()} · Stage:{" "}
                <span className="text-electric-300">
                  {dashboard?.current_stage?.title || "Initializing"}
                </span>
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {dashboard && (
              <div className="rounded-xl border border-gold-500/30 bg-gold-500/10 px-3 py-1.5 font-mono text-xs text-gold-300">
                Completion: {dashboard.completion_pct}%
              </div>
            )}
            <button
              type="button"
              onClick={handleExportBundle}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-xs text-slate-200 hover:border-electric-400"
            >
              <Download className="h-3.5 w-3.5" /> Export Backup JSON
            </button>
          </div>
        </div>

        {dashboard && (
          <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full bg-gradient-to-r from-electric-400 to-gold-400 transition-all"
              style={{ width: `${Math.min(100, dashboard.completion_pct)}%` }}
            />
          </div>
        )}
      </div>

      {/* Sub-navigation */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "overview", label: "Central Dashboard & Specs" },
          { id: "workflow", label: "12-Step Engineering Journey" },
          { id: "versions", label: "Version Checkpoints & Compare" },
          { id: "vault", label: `Artifact Vault (${files.length})` },
          { id: "dossier", label: "Release Dossier & History" },
        ].map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id as WorkspaceTab)}
            className={`rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
              tab === item.id
                ? "border-gold-400/70 bg-gold-500/15 text-white"
                : "border-slate-800 bg-obsidian-900 text-slate-300 hover:border-slate-700"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {saveSuccess && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          {saveSuccess}
        </div>
      )}

      {/* TAB 1: OVERVIEW & SPECS */}
      {tab === "overview" && (
        <div className="space-y-5">
          {dashboard && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                { label: "3D CAD Designs", val: dashboard.summary_counts.cad_designs, sec: "studio_3d" as NavSectionId },
                { label: "Circuits & PCB", val: dashboard.summary_counts.circuits, sec: "pcb_design" as NavSectionId },
                { label: "Simulations", val: dashboard.summary_counts.simulations, sec: "simulation_lab" as NavSectionId },
                { label: "Firmware Builds", val: dashboard.summary_counts.firmware_projects, sec: "firmware_lab" as NavSectionId },
                { label: "Manufacturing / BOM", val: dashboard.summary_counts.manufacturing_plans, sec: "manufacturing_lab" as NavSectionId },
                { label: "Multi-Agent Runs", val: dashboard.summary_counts.agent_runs, sec: "agents_lab" as NavSectionId },
                { label: "Pending Approvals", val: dashboard.summary_counts.pending_approvals, sec: "agents_lab" as NavSectionId },
                { label: "Memories & Files", val: `${dashboard.summary_counts.memories} / ${dashboard.summary_counts.files}`, sec: "ai_chat" as NavSectionId },
              ].map((card) => (
                <button
                  key={card.label}
                  type="button"
                  onClick={() => onNavigate?.(card.sec)}
                  className="panel-surface rounded-xl p-3.5 text-left transition hover:border-electric-500/40"
                >
                  <div className="text-[11px] text-slate-400">{card.label}</div>
                  <div className="mt-1 font-mono text-lg font-bold text-white">{card.val}</div>
                  <div className="text-[10px] text-electric-300">Open Studio -&gt;</div>
                </button>
              ))}
            </div>
          )}

          {dashboard && dashboard.modules.pending_approvals.length > 0 && (
            <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs text-amber-200">
              <div className="flex items-center justify-between">
                <span className="font-semibold">
                  <ShieldAlert className="mr-1.5 inline h-4 w-4" />
                  {dashboard.modules.pending_approvals.length} Pending Multi-Agent Approval(s)
                </span>
                <button
                  type="button"
                  onClick={() => onNavigate?.("agents_lab")}
                  className="rounded-lg border border-amber-400/50 px-2.5 py-1 text-[11px] font-semibold"
                >
                  Review in Multi-Agent Lab
                </button>
              </div>
            </div>
          )}

          <form onSubmit={handleSave} className="panel-surface space-y-4 rounded-2xl p-5">
            <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
              <h2 className="text-sm font-semibold text-white">Project Definition &amp; Baseline Specs</h2>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-3.5 py-2 text-xs font-semibold text-obsidian-950 shadow-gold hover:brightness-110 disabled:opacity-60"
              >
                {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                Save Changes
              </button>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-slate-300">Project Name</label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-sm text-slate-100 focus:border-electric-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Status</label>
                <select
                  value={status}
                  onChange={(e) => setStatus(e.target.value as ProjectStatus)}
                  className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
                >
                  <option value="concept">Concept</option>
                  <option value="architecture">Architecture</option>
                  <option value="prototyping">Prototyping</option>
                  <option value="validation">Validation</option>
                  <option value="manufacturing_ready">Manufacturing Ready</option>
                  <option value="archived">Archived</option>
                </select>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Category</label>
                <select
                  value={
                    GADGET_CATEGORIES.some((c) => c.value === category) ? category : "original_invention"
                  }
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
                >
                  {GADGET_CATEGORIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Power Target</label>
                <input
                  type="text"
                  value={specPower}
                  onChange={(e) => setSpecPower(e.target.value)}
                  placeholder="e.g. USB-C PD 5V/2A or 400mAh LiPo"
                  className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Envelope Dimensions
                </label>
                <input
                  type="text"
                  value={specDimensions}
                  onChange={(e) => setSpecDimensions(e.target.value)}
                  placeholder="e.g. 68 x 42 x 14 mm"
                  className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Engineering Brief</label>
              <textarea
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-sm text-slate-100 focus:border-electric-500 focus:outline-none"
              />
            </div>
          </form>
        </div>
      )}

      {/* TAB 2: 12-STEP WORKFLOW */}
      {tab === "workflow" && dashboard && (
        <section className="panel-surface space-y-3 rounded-2xl p-5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Layers className="h-4 w-4 text-electric-300" />
              Complete 12-Step Hardware &amp; Software Workflow (Skip Optional Stages)
            </h2>
            <span className="font-mono text-gold-300">{dashboard.completion_pct}% Complete</span>
          </div>
          <div className="space-y-2">
            {dashboard.workflow_stages.map((st) => (
              <div
                key={st.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5"
              >
                <div>
                  <div className="font-semibold text-white">
                    {st.order}. {st.title}
                  </div>
                  <div className="font-mono text-[10px] text-slate-400">
                    Module: {st.module} · Status:{" "}
                    <span
                      className={
                        st.status === "completed"
                          ? "text-emerald-300"
                          : st.status === "skipped"
                          ? "text-slate-400"
                          : "text-amber-300"
                      }
                    >
                      {st.status.toUpperCase()}
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => onNavigate?.(MODULE_ROUTE_MAP[st.module] || "welcome")}
                    className="rounded-lg border border-electric-500/40 bg-electric-500/10 px-2.5 py-1 text-[11px] text-electric-200"
                  >
                    Open Module
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      setError(null);
                      try {
                        const updated = await api.updateWorkflowStage(project.id, {
                          stage_id: st.id,
                          status: st.status === "skipped" ? "pending" : "skipped",
                        });
                        setDashboard(updated);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Failed to update workflow stage.");
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300"
                  >
                    <SkipForward className="h-3 w-3" />
                    {st.status === "skipped" ? "Unskip" : "Skip Stage"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* TAB 3: CHECKPOINTS & DESIGN COMPARISON */}
      {tab === "versions" && dashboard && (
        <section className="panel-surface space-y-4 rounded-2xl p-5 text-xs">
          <div className="flex flex-wrap items-end gap-2 border-b border-slate-800 pb-4">
            <div className="flex-1">
              <label className="mb-1 block text-slate-400">Checkpoint Label</label>
              <input
                value={cpLabel}
                onChange={(e) => setCpLabel(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-white"
              />
            </div>
            <button
              type="button"
              onClick={async () => {
                setError(null);
                try {
                  await api.createProjectCheckpoint(project.id, cpLabel);
                  await loadDashboardAndFiles();
                  await onRefreshProject(project.id);
                  setSaveSuccess("Project checkpoint saved.");
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Failed to save checkpoint.");
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2 font-semibold text-obsidian-950"
            >
              <GitCommit className="h-3.5 w-3.5" /> Save Checkpoint
            </button>
          </div>

          <div className="space-y-2">
            {dashboard.checkpoints.length === 0 ? (
              <div className="text-slate-500">No checkpoints saved yet. Create a snapshot above to enable rollback and comparison.</div>
            ) : (
              dashboard.checkpoints.map((cp) => (
                <div
                  key={cp.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-obsidian-950 p-3"
                >
                  <div>
                    <div className="font-semibold text-gold-300">{cp.label}</div>
                    <div className="font-mono text-[10px] text-slate-400">
                      {cp.created_at.slice(0, 19)} · SHA256: {cp.sha256.slice(0, 16)}...
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      setError(null);
                      try {
                        const restored = await api.restoreProjectCheckpoint(project.id, cp.id);
                        setDashboard(restored);
                        await onRefreshProject(project.id);
                        setSaveSuccess(`Restored checkpoint '${cp.label}'.`);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Failed to restore checkpoint.");
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-electric-500/40 bg-electric-500/15 px-3 py-1 text-[11px] text-electric-200"
                  >
                    <RotateCcw className="h-3 w-3" /> Restore
                  </button>
                </div>
              ))
            )}
          </div>

          {dashboard.checkpoints.length >= 2 && (
            <div className="space-y-2 border-t border-slate-800 pt-3">
              <div className="font-semibold text-white">Compare Saved Checkpoints</div>
              <div className="grid gap-2 sm:grid-cols-2">
                <select value={compareCpA} onChange={(e) => setCompareCpA(e.target.value)} className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-white">
                  {dashboard.checkpoints.map((c) => (
                    <option key={c.id} value={c.id}>{c.label}</option>
                  ))}
                </select>
                <select value={compareCpB} onChange={(e) => setCompareCpB(e.target.value)} className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-white">
                  {dashboard.checkpoints.map((c) => (
                    <option key={c.id} value={c.id}>{c.label}</option>
                  ))}
                </select>
              </div>
              {cpA && cpB && (
                <div className="grid gap-2 sm:grid-cols-2 font-mono text-[11px]">
                  <pre className="max-h-48 overflow-auto rounded-lg border border-slate-800 bg-obsidian-950 p-2 text-slate-300">
                    {JSON.stringify(cpA.snapshot, null, 2)}
                  </pre>
                  <pre className="max-h-48 overflow-auto rounded-lg border border-slate-800 bg-obsidian-950 p-2 text-slate-300">
                    {JSON.stringify(cpB.snapshot, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* TAB 4: ARTIFACT VAULT */}
      {tab === "vault" && (
        <section className="panel-surface space-y-4 rounded-2xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
                <FileCode2 className="h-4 w-4 text-electric-400" />
                Project Artifact Vault
              </h2>
              <p className="text-[11px] text-slate-400">
                Supports CAD (.step, .dxf), PCB (.kicad_pcb, .gbr), 3D (.stl, .glb), Code, Images,
                and PDFs.
              </p>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-electric-500/40 bg-electric-500/15 px-3.5 py-2 text-xs font-semibold text-electric-300 hover:bg-electric-500/25">
              {uploading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Upload className="h-3.5 w-3.5" />
              )}
              {uploading ? "Uploading..." : "Upload Artifact"}
              <input type="file" className="hidden" onChange={handleFileUpload} disabled={uploading} />
            </label>
          </div>

          {loadingFiles ? (
            <p className="text-xs text-slate-400">Loading artifacts...</p>
          ) : files.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
              No artifacts uploaded yet. Upload CAD, PCB, code, image, or PDF specifications for this
              project.
            </p>
          ) : (
            <div className="space-y-2">
              {files.map((f) => (
                <div
                  key={f.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800/80 bg-obsidian-950/80 px-3.5 py-2.5 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-slate-100">{f.original_filename}</p>
                    <p className="font-mono text-[10px] text-slate-500">
                      {f.category.toUpperCase()} · {(f.size_bytes / 1024).toFixed(1)} KB · SHA256{" "}
                      {f.sha256.slice(0, 12)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => api.downloadProjectFile(project.id, f.id, f.original_filename)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-800 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteFile(f.id)}
                      className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* TAB 5: DOSSIER & HISTORY */}
      {tab === "dossier" && (
        <div className="space-y-5">
          {dashboard && (
            <section className="panel-surface space-y-3 rounded-2xl p-5">
              <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                <h2 className="text-sm font-semibold text-white">Engineering Release Dossier</h2>
                <button
                  type="button"
                  onClick={() => {
                    const blob = new Blob([dashboard.documentation_dossier_md], { type: "text/markdown" });
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `${project.name.toLowerCase().replace(/[^a-z0-9]+/g, "_")}_dossier.md`;
                    document.body.appendChild(a);
                    a.click();
                    a.remove();
                    URL.revokeObjectURL(url);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200"
                >
                  <Download className="h-3.5 w-3.5" /> Download Dossier .md
                </button>
              </div>
              <MarkdownRenderer content={dashboard.documentation_dossier_md} />
            </section>
          )}

          <section className="panel-surface space-y-3 rounded-2xl p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <History className="h-4 w-4 text-gold-400" />
              Project History
            </h2>
            <div className="space-y-2">
              {project.history.map((entry) => (
                <div
                  key={entry.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/70 bg-obsidian-950/70 px-3.5 py-2 text-xs"
                >
                  <div>
                    <span className="text-slate-200">{entry.summary}</span>
                    <span className="ml-2 rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                      {entry.event_type}
                    </span>
                  </div>
                  <span className="font-mono text-[10px] text-slate-500">
                    {new Date(entry.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
};
