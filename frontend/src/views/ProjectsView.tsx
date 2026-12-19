import React, { useMemo, useState } from "react";
import { FolderOpen, Plus, Search, Trash2, Upload } from "lucide-react";
import { DeleteConfirmModal } from "../components/DeleteConfirmModal";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../lib/api";
import { formatCategoryLabel } from "../lib/constants";
import type { ProjectSummary } from "../types";

interface ProjectsViewProps {
  projects: ProjectSummary[];
  categories: string[];
  loading: boolean;
  onOpenNewProject: () => void;
  onOpenProject: (projectId: string) => void;
  onDeleteProject: (projectId: string) => Promise<void>;
  onImportedProject?: (projectId: string) => Promise<void>;
}

export const ProjectsView: React.FC<ProjectsViewProps> = ({
  projects,
  categories,
  loading,
  onOpenNewProject,
  onOpenProject,
  onDeleteProject,
  onImportedProject,
}) => {
  const [search, setSearch] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [selectedStatus, setSelectedStatus] = useState<string>("all");
  const [deleteTarget, setDeleteTarget] = useState<ProjectSummary | null>(null);
  const [importErr, setImportErr] = useState<string | null>(null);

  const filtered = useMemo(() => {
    return projects.filter((p) => {
      if (selectedCategory !== "all" && p.category !== selectedCategory) return false;
      if (selectedStatus !== "all" && p.status !== selectedStatus) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        return (
          p.name.toLowerCase().includes(q) ||
          p.description.toLowerCase().includes(q) ||
          p.category.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [projects, selectedCategory, selectedStatus, search]);

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">My Engineering Projects</h1>
          <p className="text-xs text-slate-400">
            Organize hardware concepts by category, inspect status, and reopen saved workspaces.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-700 bg-obsidian-900 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-electric-400">
            <Upload className="h-3.5 w-3.5" />
            Import Backup JSON
            <input
              type="file"
              accept=".json,application/json"
              className="hidden"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                setImportErr(null);
                try {
                  const text = await file.text();
                  const parsed = JSON.parse(text);
                  const res = await api.importProjectBundle(parsed);
                  await onImportedProject?.(res.project_id);
                } catch (err) {
                  setImportErr(err instanceof Error ? err.message : "Failed to import project bundle.");
                } finally {
                  e.target.value = "";
                }
              }}
            />
          </label>
          <button
            type="button"
            onClick={onOpenNewProject}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2 text-xs font-semibold text-obsidian-950 shadow-gold hover:brightness-110"
          >
            <Plus className="h-4 w-4" />
            New Project
          </button>
        </div>
      </div>
      {importErr && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          {importErr}
        </div>
      )}

      {/* Filters */}
      <div className="panel-surface grid gap-3 rounded-xl p-3.5 sm:grid-cols-12">
        <div className="relative sm:col-span-6">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search projects by name, brief, or category..."
            className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-2 pl-9 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
          />
        </div>

        <div className="sm:col-span-3">
          <select
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
          >
            <option value="all">All Categories</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {formatCategoryLabel(cat)}
              </option>
            ))}
          </select>
        </div>

        <div className="sm:col-span-3">
          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
          >
            <option value="all">All Statuses</option>
            <option value="concept">Concept</option>
            <option value="architecture">Architecture</option>
            <option value="prototyping">Prototyping</option>
            <option value="validation">Validation</option>
            <option value="manufacturing_ready">Manufacturing Ready</option>
            <option value="archived">Archived</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="panel-surface rounded-xl p-8 text-center text-xs text-slate-400">
          Loading projects...
        </div>
      ) : filtered.length === 0 ? (
        <div className="panel-surface rounded-xl border-dashed p-10 text-center">
          <p className="text-sm font-medium text-slate-300">No matching projects found</p>
          <p className="mt-1 text-xs text-slate-500">
            Adjust your filters or create a new gadget engineering project.
          </p>
        </div>
      ) : (
        <div className="grid gap-3.5 md:grid-cols-2">
          {filtered.map((project) => (
            <div
              key={project.id}
              className="panel-surface flex flex-col justify-between rounded-xl p-4 transition hover:border-electric-500/35"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <span className="rounded bg-obsidian-800 px-2 py-0.5 font-mono text-[10px] text-gold-300">
                    {formatCategoryLabel(project.category)}
                  </span>
                  <StatusBadge status={project.status} />
                </div>

                <h3 className="mt-3 text-base font-semibold text-white">{project.name}</h3>
                <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-400">
                  {project.description || "No engineering brief provided."}
                </p>
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-3">
                <div className="font-mono text-[10px] text-slate-500">
                  <div>
                    {project.component_count} components · {project.file_count} files
                  </div>
                  <div>Updated {new Date(project.updated_at).toLocaleDateString()}</div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(project)}
                    title="Delete project"
                    className="rounded-lg border border-slate-800 p-2 text-slate-400 hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenProject(project.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-electric-500/40 bg-electric-500/15 px-3 py-1.5 text-xs font-semibold text-electric-300 hover:bg-electric-500/25"
                  >
                    <FolderOpen className="h-3.5 w-3.5" />
                    Open Workspace
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <DeleteConfirmModal
        open={deleteTarget !== null}
        projectName={deleteTarget?.name || ""}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={async () => {
          if (deleteTarget) {
            await onDeleteProject(deleteTarget.id);
            setDeleteTarget(null);
          }
        }}
      />
    </div>
  );
};
