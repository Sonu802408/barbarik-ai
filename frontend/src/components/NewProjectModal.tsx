import React, { useEffect, useState } from "react";
import { Loader2, Sparkles, X } from "lucide-react";
import { GADGET_CATEGORIES } from "../lib/constants";
import type { ProjectStatus } from "../types";

interface NewProjectModalProps {
  open: boolean;
  initialDescription?: string;
  onClose: () => void;
  onCreate: (payload: {
    name: string;
    description: string;
    category: string;
    status: ProjectStatus;
  }) => Promise<void>;
}

export const NewProjectModal: React.FC<NewProjectModalProps> = ({
  open,
  initialDescription = "",
  onClose,
  onCreate,
}) => {
  const [name, setName] = useState("");
  const [description, setDescription] = useState(initialDescription);
  const [category, setCategory] = useState("original_invention");
  const [customCategory, setCustomCategory] = useState("");
  const [status, setStatus] = useState<ProjectStatus>("concept");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setDescription(initialDescription);
      setError(null);
    }
  }, [open, initialDescription]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const resolvedCategory =
      category === "__custom__" ? customCategory.trim().toLowerCase().replace(/\s+/g, "_") : category;

    if (!resolvedCategory || resolvedCategory.length < 2) {
      setError("Please provide a valid category name.");
      return;
    }

    setSubmitting(true);
    try {
      await onCreate({
        name: name.trim(),
        description: description.trim(),
        category: resolvedCategory,
        status,
      });
      setName("");
      setDescription("");
      setCustomCategory("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="panel-surface gold-accent-border w-full max-w-lg rounded-2xl p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-gold-400" />
            <h2 className="text-base font-semibold text-white">Create Engineering Project</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Project Name</label>
            <input
              type="text"
              required
              minLength={2}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. PulseRing Bio-Tracker Gen 1"
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
              >
                {GADGET_CATEGORIES.map((cat) => (
                  <option key={cat.value} value={cat.value}>
                    {cat.label}
                  </option>
                ))}
                <option value="__custom__">+ Custom Category...</option>
              </select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Initial Status
              </label>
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
              </select>
            </div>
          </div>

          {category === "__custom__" && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Custom Gadget Category
              </label>
              <input
                type="text"
                required
                value={customCategory}
                onChange={(e) => setCustomCategory(e.target.value)}
                placeholder="e.g. underwater_telemetry"
                className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
              />
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Engineering Brief & Goals
            </label>
            <textarea
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe form factor, power constraints, sensors, connectivity, materials, or target user experience..."
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-800 px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2 text-xs font-semibold text-obsidian-950 shadow-gold hover:brightness-110 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Create Project
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
