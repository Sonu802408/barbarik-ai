import React, { useState } from "react";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Box,
  Boxes,
  CircuitBoard,
  Cpu,
  Factory,
  FolderOpen,
  MessageSquareCode,
  Microchip,
  Plus,
  Sparkles,
} from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { formatCategoryLabel } from "../lib/constants";
import type { NavSectionId, ProjectSummary } from "../types";

interface WelcomeViewProps {
  projects: ProjectSummary[];
  onStartFromPrompt: (promptText: string) => void;
  onOpenNewProject: () => void;
  onOpenProject: (projectId: string) => void;
  onNavigate: (section: NavSectionId) => void;
}

const MODULE_SHORTCUTS: Array<{
  section: NavSectionId;
  title: string;
  subtitle: string;
  step: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  {
    section: "ai_chat",
    title: "AI Engineering Chat",
    subtitle: "Modular LLM Reasoning Core",
    step: "Step 2",
    icon: MessageSquareCode,
  },
  {
    section: "gadget_engine",
    title: "Universal Gadget Engine",
    subtitle: "Idea -> Domains, Feasibility & Roadmap",
    step: "Step 3",
    icon: Cpu,
  },
  {
    section: "studio_3d",
    title: "3D Design Studio",
    subtitle: "Parametric CAD, Assemblies & Export",
    step: "Step 4",
    icon: Box,
  },
  {
    section: "electronics_studio",
    title: "Electronics Studio",
    subtitle: "Circuits, Calculators & Datasheets",
    step: "Step 5",
    icon: Cpu,
  },
  {
    section: "pcb_design",
    title: "PCB Design",
    subtitle: "KiCad Layout, DRC & Exports",
    step: "Step 5",
    icon: CircuitBoard,
  },
  {
    section: "simulation_lab",
    title: "Simulation Lab",
    subtitle: "Electronics, FEA, Thermal, Robotics & Physics",
    step: "Step 6",
    icon: Activity,
  },
  {
    section: "firmware_lab",
    title: "Firmware Lab",
    subtitle: "MCU Code, Protocols, TinyML & OTA",
    step: "Step 7",
    icon: Microchip,
  },
  {
    section: "manufacturing_lab",
    title: "Manufacturing Lab",
    subtitle: "DFM & BOM Costing",
    step: "Step 8",
    icon: Factory,
  },
  {
    section: "component_library",
    title: "Engineering Knowledge Base",
    subtitle: "Standards, Protocols & Components",
    step: "Step 3",
    icon: Boxes,
  },
  {
    section: "documentation",
    title: "Documentation",
    subtitle: "Datasheets & Reports",
    step: "Step 10",
    icon: BookOpen,
  },
];

export const WelcomeView: React.FC<WelcomeViewProps> = ({
  projects,
  onStartFromPrompt,
  onOpenNewProject,
  onOpenProject,
  onNavigate,
}) => {
  const [gadgetPrompt, setGadgetPrompt] = useState("");

  const handleSubmitPrompt = (e: React.FormEvent) => {
    e.preventDefault();
    onStartFromPrompt(gadgetPrompt.trim());
  };

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      {/* Hero & Universal Gadget Prompt */}
      <section className="panel-surface gold-accent-border relative overflow-hidden rounded-2xl p-6 sm:p-8">
        <div className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-electric-500/10 blur-3xl" />
        <div className="relative space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-gold-500/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-gold-300">
                <Sparkles className="h-3.5 w-3.5" />
                BARBARIK AI · Universal Gadget Engineering
              </div>
              <h1 className="mt-3 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                From Imagination to{" "}
                <span className="bg-gradient-to-r from-gold-300 to-electric-400 bg-clip-text text-transparent">
                  Engineering Reality.
                </span>
              </h1>
              <p className="mt-1.5 max-w-2xl text-xs leading-relaxed text-slate-400 sm:text-sm">
                Start any hardware project—from wearables, drones, and smart-home nodes to robotics
                or completely original inventions. Capture your concept below to initialize a
                structured engineering project.
              </p>
            </div>

            <button
              type="button"
              onClick={onOpenNewProject}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2.5 text-xs font-semibold text-obsidian-950 shadow-gold transition hover:brightness-110"
            >
              <Plus className="h-4 w-4" />
              New Project
            </button>
          </div>

          <form onSubmit={handleSubmitPrompt} className="space-y-3">
            <div className="rounded-xl border border-slate-700/80 bg-obsidian-950/95 p-3 focus-within:border-electric-500/70 focus-within:shadow-electric transition">
              <textarea
                rows={4}
                value={gadgetPrompt}
                onChange={(e) => setGadgetPrompt(e.target.value)}
                placeholder="Describe any gadget you want to build..."
                className="w-full resize-none bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
              />
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2.5">
                <span className="font-mono text-[11px] text-slate-500">
                  Initializes a persisted project brief in PostgreSQL/SQLAlchemy
                </span>
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-electric-500/40 bg-electric-500/15 px-3.5 py-1.5 text-xs font-semibold text-electric-300 transition hover:bg-electric-500/25"
                >
                  Initialize Gadget Project
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </form>
        </div>
      </section>

      {/* Recent Projects */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold tracking-wide text-slate-200">Recent Projects</h2>
          <button
            type="button"
            onClick={() => onNavigate("projects")}
            className="text-xs font-medium text-electric-300 hover:text-electric-200"
          >
            View all projects →
          </button>
        </div>

        {projects.length > 0 ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {projects.slice(0, 6).map((project) => (
              <button
                key={project.id}
                type="button"
                onClick={() => onOpenProject(project.id)}
                className="panel-surface group flex flex-col justify-between rounded-xl p-4 text-left transition hover:border-electric-500/40 hover:shadow-electric"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <span className="rounded bg-obsidian-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                      {formatCategoryLabel(project.category)}
                    </span>
                    <StatusBadge status={project.status} />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-white group-hover:text-electric-300 transition">
                    {project.name}
                  </h3>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                    {project.description || "No engineering brief added yet."}
                  </p>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-2.5 font-mono text-[10px] text-slate-500">
                  <span>
                    {project.component_count} parts · {project.file_count} files
                  </span>
                  <span className="inline-flex items-center gap-1 text-electric-400">
                    <FolderOpen className="h-3 w-3" />
                    Open
                  </span>
                </div>
              </button>
            ))}
          </div>
        ) : (
          <div className="panel-surface flex flex-col items-center justify-center rounded-xl border-dashed p-8 text-center">
            <Box className="h-8 w-8 text-slate-600" />
            <p className="mt-2 text-sm font-medium text-slate-300">No engineering projects yet</p>
            <p className="mt-1 max-w-md text-xs text-slate-500">
              Describe a gadget above or click New Project to start building your hardware portfolio.
            </p>
          </div>
        )}
      </section>

      {/* Engineering Module Shortcuts */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold tracking-wide text-slate-200">
            Engineering Module Shortcuts
          </h2>
          <span className="font-mono text-[11px] text-slate-500">
            Modular Platform Architecture (Steps 1–10)
          </span>
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {MODULE_SHORTCUTS.map((mod) => {
            const Icon = mod.icon;
            return (
              <button
                key={mod.section}
                type="button"
                onClick={() => onNavigate(mod.section)}
                className="panel-surface group flex items-center gap-3 rounded-xl p-3.5 text-left transition hover:border-gold-500/40"
              >
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-slate-800 bg-obsidian-950 text-gold-400 group-hover:border-gold-500/40 group-hover:text-electric-300 transition">
                  <Icon className="h-5 w-5" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-slate-100">
                      {mod.title}
                    </span>
                    <span className="rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[9px] text-slate-400">
                      {mod.step}
                    </span>
                  </div>
                  <p className="truncate text-[11px] text-slate-400">{mod.subtitle}</p>
                </div>
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
};
