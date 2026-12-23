import type { NavSectionId, ProjectStatus } from "../types";

export interface CategoryOption {
  value: string;
  label: string;
}

export const GADGET_CATEGORIES: CategoryOption[] = [
  { value: "smartphones_power", label: "Smartphones, Tablets & Power" },
  { value: "wearables", label: "Smartwatches, Rings & Wearables" },
  { value: "smart_home_iot", label: "Smart Home & IoT" },
  { value: "computing_peripherals", label: "Computers, Keyboards & Mice" },
  { value: "imaging_drones_audio", label: "Cameras, Drones & Audio" },
  { value: "gaming_controllers", label: "Gaming Devices & Controllers" },
  { value: "health_fitness", label: "Health & Fitness Tech" },
  { value: "automotive_travel", label: "Automotive & Travel" },
  { value: "kitchen_grooming", label: "Kitchen & Grooming Electronics" },
  { value: "robotics", label: "Robotics & Mechatronics" },
  { value: "original_invention", label: "Original / Experimental Invention" },
];

export const PROJECT_STATUS_META: Record<
  ProjectStatus,
  { label: string; colorClass: string; dotClass: string }
> = {
  concept: {
    label: "Concept",
    colorClass: "bg-sky-500/10 text-sky-300 border-sky-500/30",
    dotClass: "bg-sky-400",
  },
  architecture: {
    label: "Architecture",
    colorClass: "bg-indigo-500/10 text-indigo-300 border-indigo-500/30",
    dotClass: "bg-indigo-400",
  },
  prototyping: {
    label: "Prototyping",
    colorClass: "bg-amber-500/10 text-amber-300 border-amber-500/30",
    dotClass: "bg-amber-400",
  },
  validation: {
    label: "Validation",
    colorClass: "bg-purple-500/10 text-purple-300 border-purple-500/30",
    dotClass: "bg-purple-400",
  },
  manufacturing_ready: {
    label: "Mfg Ready",
    colorClass: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
    dotClass: "bg-emerald-400",
  },
  archived: {
    label: "Archived",
    colorClass: "bg-slate-500/10 text-slate-400 border-slate-500/30",
    dotClass: "bg-slate-400",
  },
};

export interface SidebarNavItem {
  id: NavSectionId;
  label: string;
  group: "workspace" | "studios" | "system";
  moduleId?: string;
}

export const SIDEBAR_ITEMS: SidebarNavItem[] = [
  { id: "new_project", label: "New Project", group: "workspace" },
  { id: "projects", label: "My Projects", group: "workspace" },
  { id: "ai_chat", label: "AI Engineering Chat", group: "studios", moduleId: "ai_brain" },
  { id: "video_studio", label: "Video Cut Studio", group: "studios" },
  { id: "gadget_engine", label: "Gadget Engine", group: "studios", moduleId: "universal_gadget_engine" },
  { id: "studio_3d", label: "3D Design Studio", group: "studios", moduleId: "cad_engineering" },
  { id: "electronics_studio", label: "Electronics Studio", group: "studios", moduleId: "electronics_circuit" },
  { id: "pcb_design", label: "PCB Design", group: "studios", moduleId: "pcb_engineering" },
  { id: "simulation_lab", label: "Simulation Lab", group: "studios", moduleId: "simulation_testing" },
  { id: "firmware_lab", label: "Firmware Lab", group: "studios", moduleId: "firmware_embedded" },
  { id: "manufacturing_lab", label: "Manufacturing Lab", group: "studios", moduleId: "manufacturing_cost" },
  { id: "agents_lab", label: "Multi-Agent Lab", group: "studios", moduleId: "ai_engineering_agents" },
  { id: "component_library", label: "Knowledge Base", group: "studios", moduleId: "universal_gadget_engine" },
  { id: "documentation", label: "Documentation", group: "system", moduleId: "documentation_reporting" },
  { id: "settings", label: "Settings", group: "system" },
];

export function formatCategoryLabel(value: string): string {
  const match = GADGET_CATEGORIES.find((c) => c.value === value);
  if (match) return match.label;
  return value
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}
