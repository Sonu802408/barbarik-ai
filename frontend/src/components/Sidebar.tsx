import React from "react";
import {
  Activity,
  BookOpen,
  Bot,
  Box,
  Boxes,
  CircuitBoard,
  Cpu,
  Factory,
  FolderKanban,
  LogOut,
  MessageSquareCode,
  Microchip,
  PlusCircle,
  Scissors,
  Settings,
} from "lucide-react";
import { SIDEBAR_ITEMS } from "../lib/constants";
import type { NavSectionId, User } from "../types";
import { BrandLogo } from "./BrandLogo";

interface SidebarProps {
  activeSection: NavSectionId;
  onSelectSection: (section: NavSectionId) => void;
  onOpenNewProject: () => void;
  user: User;
  onLogout: () => void;
}

const ICON_MAP: Record<NavSectionId, React.ComponentType<{ className?: string }>> = {
  welcome: Boxes,
  new_project: PlusCircle,
  projects: FolderKanban,
  project_workspace: FolderKanban,
  ai_chat: MessageSquareCode,
  video_studio: Scissors,
  gadget_engine: Cpu,
  studio_3d: Box,
  electronics_studio: Cpu,
  pcb_design: CircuitBoard,
  simulation_lab: Activity,
  firmware_lab: Microchip,
  manufacturing_lab: Factory,
  agents_lab: Bot,
  component_library: Boxes,
  documentation: BookOpen,
  settings: Settings,
};

export const Sidebar: React.FC<SidebarProps> = ({
  activeSection,
  onSelectSection,
  onOpenNewProject,
  user,
  onLogout,
}) => {
  const renderGroup = (title: string, group: "workspace" | "studios" | "system") => {
    const items = SIDEBAR_ITEMS.filter((item) => item.group === group);
    return (
      <div className="space-y-1">
        <div className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">
          {title}
        </div>
        {items.map((item) => {
          const Icon = ICON_MAP[item.id];
          const isNewProject = item.id === "new_project";
          const isActive =
            activeSection === item.id ||
            (item.id === "projects" && activeSection === "project_workspace");

          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                if (isNewProject) {
                  onOpenNewProject();
                } else {
                  onSelectSection(item.id);
                }
              }}
              className={`group flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                isNewProject
                  ? "border border-gold-500/35 bg-gold-500/10 text-gold-300 hover:bg-gold-500/20"
                  : isActive
                  ? "border border-electric-500/35 bg-electric-500/10 text-electric-300 shadow-electric"
                  : "border border-transparent text-slate-300 hover:border-slate-800 hover:bg-obsidian-800/80 hover:text-white"
              }`}
            >
              <Icon
                className={`h-4 w-4 shrink-0 ${
                  isNewProject
                    ? "text-gold-400"
                    : isActive
                    ? "text-electric-400"
                    : "text-slate-400 group-hover:text-slate-200"
                }`}
              />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}
      </div>
    );
  };

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-slate-800/80 bg-obsidian-900/95">
      <button
        type="button"
        onClick={() => onSelectSection("welcome")}
        className="flex items-center justify-between border-b border-slate-800/80 px-4 py-3.5 text-left transition hover:bg-obsidian-850"
        title="Return to BARBARIK AI Welcome Workspace"
      >
        <BrandLogo />
      </button>

      <nav className="flex-1 space-y-3 overflow-y-auto px-2.5 py-3">
        {renderGroup("Workspace", "workspace")}
        {renderGroup("Engineering Studios", "studios")}
        {renderGroup("System", "system")}
      </nav>

      <div className="border-t border-slate-800/80 p-3">
        <div className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-obsidian-950/90 px-3 py-2">
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-slate-200">{user.full_name}</p>
            <p className="truncate font-mono text-[10px] text-slate-500">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            title="Sign out"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-500/10 hover:text-rose-300"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </aside>
  );
};
