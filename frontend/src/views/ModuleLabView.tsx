import React from "react";
import { CheckCircle2, Layers, PlugZap, Wrench } from "lucide-react";
import type { EngineeringModuleDescriptor, ProjectDetail } from "../types";

interface ModuleLabViewProps {
  title: string;
  moduleDescriptor?: EngineeringModuleDescriptor;
  activeProject: ProjectDetail | null;
  onOpenProjectWorkspace: () => void;
}

export const ModuleLabView: React.FC<ModuleLabViewProps> = ({
  title,
  moduleDescriptor,
  activeProject,
  onOpenProjectWorkspace,
}) => {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="panel-surface gold-accent-border rounded-2xl p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-electric-500/30 bg-electric-500/10 px-3 py-1 font-mono text-[11px] text-electric-300">
              <PlugZap className="h-3.5 w-3.5" />
              {moduleDescriptor
                ? `STEP ${moduleDescriptor.step_number} MODULE · INTERFACE READY`
                : "FUTURE MODULE CONTRACT"}
            </div>
            <h1 className="text-2xl font-bold text-white">
              {moduleDescriptor?.name || title}
            </h1>
            <p className="max-w-2xl text-xs leading-relaxed text-slate-400 sm:text-sm">
              {moduleDescriptor?.description ||
                "This engineering studio has an established backend contract and project data slot ready for upcoming development steps."}
            </p>
          </div>

          <span className="rounded-lg border border-gold-500/30 bg-gold-500/10 px-3 py-1.5 font-mono text-xs text-gold-300">
            Status: {moduleDescriptor?.status || "interface_ready"}
          </span>
        </div>
      </div>

      {moduleDescriptor && (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="panel-surface rounded-2xl p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Wrench className="h-4 w-4 text-gold-400" />
              Planned Capabilities (Step {moduleDescriptor.step_number})
            </h2>
            <ul className="space-y-2 text-xs text-slate-300">
              {moduleDescriptor.future_capabilities.map((cap) => (
                <li key={cap} className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-electric-400" />
                  <span>{cap}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="panel-surface rounded-2xl p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Layers className="h-4 w-4 text-electric-400" />
              Step 1 Integration Contract
            </h2>
            <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-3 font-mono text-[11px] text-electric-300">
              {moduleDescriptor.integration_contract}
            </div>
            <div>
              <span className="text-xs font-medium text-slate-300">
                Supported Artifact Categories
              </span>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {moduleDescriptor.supported_file_categories.map((cat) => (
                  <span
                    key={cat}
                    className="rounded-md border border-slate-800 bg-obsidian-950 px-2.5 py-1 font-mono text-[10px] uppercase text-slate-300"
                  >
                    {cat}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="panel-surface flex flex-wrap items-center justify-between gap-4 rounded-2xl p-5">
        <div>
          <h3 className="text-sm font-semibold text-white">
            {activeProject
              ? `Ready to attach ${title} artifacts to "${activeProject.name}"`
              : "Step 1 Artifact & Specification Storage Available"}
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            While automated synthesis unlocks in future steps, you can already upload schematics,
            CAD/PCB files, datasheets, and code into the Project Artifact Vault.
          </p>
        </div>
        {activeProject && (
          <button
            type="button"
            onClick={onOpenProjectWorkspace}
            className="rounded-xl border border-electric-500/40 bg-electric-500/15 px-4 py-2 text-xs font-semibold text-electric-300 hover:bg-electric-500/25"
          >
            Open Project Artifact Vault
          </button>
        )}
      </div>
    </div>
  );
};
