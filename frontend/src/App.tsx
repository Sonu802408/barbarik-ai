import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Loader2, Menu, X } from "lucide-react";
import { AuthScreen } from "./components/AuthScreen";
import { NewProjectModal } from "./components/NewProjectModal";
import { RightPanel } from "./components/RightPanel";
import { Sidebar } from "./components/Sidebar";
import { useAuth } from "./context/AuthContext";
import { api } from "./lib/api";
import { SIDEBAR_ITEMS } from "./lib/constants";
import type {
  AIProviderStatus,
  EngineeringModuleDescriptor,
  HealthStatus,
  NavSectionId,
  ProjectDetail,
  ProjectHistoryEntry,
  ProjectStatus,
  ProjectSummary,
} from "./types";
import { AiChatView } from "./views/AiChatView";
import { AgentsDashboardView } from "./views/AgentsDashboardView";
import { ElectronicsStudioView } from "./views/ElectronicsStudioView";
import { FirmwareLabView } from "./views/FirmwareLabView";
import { ManufacturingLabView } from "./views/ManufacturingLabView";
import { ModuleLabView } from "./views/ModuleLabView";
import { PcbDesignView } from "./views/PcbDesignView";
import { ProjectsView } from "./views/ProjectsView";
import { ProjectWorkspaceView } from "./views/ProjectWorkspaceView";
import { SettingsView } from "./views/SettingsView";
import { SimulationLabView } from "./views/SimulationLabView";
import { Studio3DView } from "./views/Studio3DView";
import { UniversalGadgetEngineView } from "./views/UniversalGadgetEngineView";
import { VideoCutStudioView } from "./views/VideoCutStudioView";
import { WelcomeView } from "./views/WelcomeView";

const ACTIVE_PROJECT_KEY = "barbarik_active_project_id";

const DashboardShell: React.FC = () => {
  const { user, logout } = useAuth();
  const activeProjectStorageKey = user ? `${ACTIVE_PROJECT_KEY}_${user.id}` : ACTIVE_PROJECT_KEY;
  const [activeSection, setActiveSection] = useState<NavSectionId>("welcome");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [activeProject, setActiveProject] = useState<ProjectDetail | null>(null);
  const [recentActivity, setRecentActivity] = useState<ProjectHistoryEntry[]>([]);
  const [modules, setModules] = useState<EngineeringModuleDescriptor[]>([]);
  const [aiStatus, setAiStatus] = useState<AIProviderStatus | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);

  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const [prefillDescription, setPrefillDescription] = useState("");

  const refreshDiagnostics = useCallback(async () => {
    const [healthData, aiData, modData] = await Promise.all([
      api.getHealth(),
      api.getAIStatus(),
      api.listModules(),
    ]);
    setHealth(healthData);
    setAiStatus(aiData);
    setModules(modData.modules);
  }, []);

  const loadProjectsAndActivity = useCallback(async () => {
    setLoadingProjects(true);
    try {
      const [projRes, actRes] = await Promise.all([
        api.listProjects(),
        api.getRecentActivity(12),
      ]);
      setProjects(projRes.items);
      setCategories(projRes.categories);
      setRecentActivity(actRes);
    } catch (err) {
      setWorkspaceError(err instanceof Error ? err.message : "Failed to load workspace data.");
    } finally {
      setLoadingProjects(false);
    }
  }, []);

  const loadProjectDetail = useCallback(async (projectId: string) => {
    try {
      const detail = await api.getProject(projectId);
      setActiveProject(detail);
      localStorage.setItem(activeProjectStorageKey, projectId);
    } catch {
      localStorage.removeItem(activeProjectStorageKey);
      setActiveProject(null);
    }
  }, [activeProjectStorageKey]);

  useEffect(() => {
    loadProjectsAndActivity();
    refreshDiagnostics().catch(() => {});
    const savedId = localStorage.getItem(activeProjectStorageKey);
    if (savedId) {
      loadProjectDetail(savedId);
    }
  }, [loadProjectsAndActivity, refreshDiagnostics, loadProjectDetail, activeProjectStorageKey]);

  useEffect(() => {
    const onNavEvent = (ev: Event) => {
      const custom = ev as CustomEvent<NavSectionId>;
      if (custom.detail) {
        setActiveSection(custom.detail);
      }
    };
    window.addEventListener("barbarik:navigate-section", onNavEvent);
    return () => window.removeEventListener("barbarik:navigate-section", onNavEvent);
  }, []);

  const handleOpenProject = async (projectId: string) => {
    await loadProjectDetail(projectId);
    setActiveSection("project_workspace");
  };

  const handleCreateProject = async (payload: {
    name: string;
    description: string;
    category: string;
    status: ProjectStatus;
  }) => {
    const created = await api.createProject(payload);
    setActiveProject(created);
    localStorage.setItem(activeProjectStorageKey, created.id);
    await loadProjectsAndActivity();
    setActiveSection("project_workspace");
  };

  const handleSaveProject = async (
    projectId: string,
    payload: Partial<{
      name: string;
      description: string;
      category: string;
      status: ProjectStatus;
      specifications_json: Record<string, unknown>;
    }>
  ) => {
    const updated = await api.updateProject(projectId, payload);
    setActiveProject(updated);
    await loadProjectsAndActivity();
  };

  const handleDeleteProject = async (projectId: string) => {
    await api.deleteProject(projectId);
    if (activeProject?.id === projectId) {
      setActiveProject(null);
      localStorage.removeItem(activeProjectStorageKey);
      if (activeSection === "project_workspace") {
        setActiveSection("projects");
      }
    }
    await loadProjectsAndActivity();
  };

  const handleAddComponent = async (
    projectId: string,
    payload: {
      name: string;
      part_number?: string;
      subsystem: string;
      quantity: number;
      notes: string;
    }
  ) => {
    await api.addComponent(projectId, payload);
    await loadProjectDetail(projectId);
    await loadProjectsAndActivity();
  };

  const handleRemoveComponent = async (projectId: string, componentId: string) => {
    await api.deleteComponent(projectId, componentId);
    await loadProjectDetail(projectId);
    await loadProjectsAndActivity();
  };

  const activeModuleDescriptor = useMemo(() => {
    const navItem = SIDEBAR_ITEMS.find((item) => item.id === activeSection);
    if (!navItem?.moduleId) return undefined;
    return modules.find((m) => m.id === navItem.moduleId);
  }, [activeSection, modules]);

  if (!user) return null;

  const renderCentralWorkspace = () => {
    switch (activeSection) {
      case "welcome":
        return (
          <WelcomeView
            projects={projects}
            onStartFromPrompt={(text) => {
              setPrefillDescription(text);
              setNewProjectOpen(true);
            }}
            onOpenNewProject={() => {
              setPrefillDescription("");
              setNewProjectOpen(true);
            }}
            onOpenProject={handleOpenProject}
            onNavigate={setActiveSection}
          />
        );
      case "projects":
        return (
          <ProjectsView
            projects={projects}
            categories={categories}
            loading={loadingProjects}
            onOpenNewProject={() => {
              setPrefillDescription("");
              setNewProjectOpen(true);
            }}
            onOpenProject={handleOpenProject}
            onDeleteProject={handleDeleteProject}
            onImportedProject={async (newPid) => {
              await loadProjectsAndActivity();
              await handleOpenProject(newPid);
            }}
          />
        );
      case "project_workspace":
      case "documentation":
        return activeProject ? (
          <ProjectWorkspaceView
            project={activeProject}
            initialTab={activeSection === "documentation" ? "dossier" : "overview"}
            onBack={() => setActiveSection("projects")}
            onNavigate={setActiveSection}
            onSaveProject={handleSaveProject}
            onRefreshProject={async (id) => {
              await loadProjectDetail(id);
              await loadProjectsAndActivity();
            }}
          />
        ) : (
          <ProjectsView
            projects={projects}
            categories={categories}
            loading={loadingProjects}
            onOpenNewProject={() => {
              setPrefillDescription("");
              setNewProjectOpen(true);
            }}
            onOpenProject={handleOpenProject}
            onDeleteProject={handleDeleteProject}
            onImportedProject={async (newPid) => {
              await loadProjectsAndActivity();
              await handleOpenProject(newPid);
            }}
          />
        );
      case "ai_chat":
        return (
          <AiChatView
            aiStatus={aiStatus}
            activeProject={activeProject}
            onRefreshDiagnostics={refreshDiagnostics}
            onPromptExecuted={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "video_studio":
        return <VideoCutStudioView onOpenAiChat={() => setActiveSection("ai_chat")} />;
      case "gadget_engine":
      case "component_library":
        return (
          <UniversalGadgetEngineView
            aiStatus={aiStatus}
            activeProject={activeProject}
            initialTab={activeSection === "component_library" ? "knowledge" : "idea"}
            onProjectGenerated={async (proj) => {
              setActiveProject(proj);
              localStorage.setItem(activeProjectStorageKey, proj.id);
              await loadProjectsAndActivity();
            }}
            onProjectUpdated={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "studio_3d":
        return (
          <Studio3DView
            activeProject={activeProject}
            aiStatus={aiStatus}
            onDesignChanged={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "electronics_studio":
        return (
          <ElectronicsStudioView
            activeProject={activeProject}
            aiStatus={aiStatus}
            onUpdated={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "pcb_design":
        return (
          <PcbDesignView
            activeProject={activeProject}
            onUpdated={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "simulation_lab":
        return (
          <SimulationLabView
            activeProject={activeProject}
            aiStatus={aiStatus}
            onUpdated={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "firmware_lab":
        return (
          <FirmwareLabView
            activeProject={activeProject}
            aiStatus={aiStatus}
            onUpdated={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "manufacturing_lab":
        return (
          <ManufacturingLabView
            activeProject={activeProject}
            onUpdated={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "agents_lab":
        return (
          <AgentsDashboardView
            activeProject={activeProject}
            aiStatus={aiStatus}
            onUpdated={async () => {
              if (activeProject) await loadProjectDetail(activeProject.id);
              await loadProjectsAndActivity();
            }}
          />
        );
      case "settings":
        return (
          <SettingsView
            user={user}
            health={health}
            aiStatus={aiStatus}
            onRefreshDiagnostics={refreshDiagnostics}
          />
        );
      default: {
        const navLabel =
          SIDEBAR_ITEMS.find((item) => item.id === activeSection)?.label || "Engineering Studio";
        return (
          <ModuleLabView
            title={navLabel}
            moduleDescriptor={activeModuleDescriptor}
            activeProject={activeProject}
            onOpenProjectWorkspace={() => setActiveSection("project_workspace")}
          />
        );
      }
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-obsidian-950 text-slate-100">
      {/* Desktop Left Sidebar */}
      <div className="hidden lg:block">
        <Sidebar
          activeSection={activeSection}
          onSelectSection={setActiveSection}
          onOpenNewProject={() => {
            setPrefillDescription("");
            setNewProjectOpen(true);
          }}
          user={user}
          onLogout={logout}
        />
      </div>

      {/* Mobile Sidebar Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="relative h-full">
            <Sidebar
              activeSection={activeSection}
              onSelectSection={(sec) => {
                setActiveSection(sec);
                setMobileMenuOpen(false);
              }}
              onOpenNewProject={() => {
                setPrefillDescription("");
                setNewProjectOpen(true);
                setMobileMenuOpen(false);
              }}
              user={user}
              onLogout={logout}
            />
            <button
              type="button"
              onClick={() => setMobileMenuOpen(false)}
              className="absolute right-2 top-3 rounded-lg p-1 text-slate-400 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileMenuOpen(false)} />
        </div>
      )}

      {/* Central Workspace */}
      <div className="flex min-w-0 flex-1 flex-col bg-engineering-grid">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-800/80 bg-obsidian-900/80 px-4 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-300 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 text-xs">
              <span className="font-mono text-gold-400">BARBARIK AI</span>
              <span className="text-slate-600">/</span>
              <span className="font-medium text-slate-200">
                {activeSection === "welcome"
                  ? "Engineering Command Center"
                  : activeSection === "project_workspace" && activeProject
                  ? activeProject.name
                  : SIDEBAR_ITEMS.find((i) => i.id === activeSection)?.label}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 font-mono text-[11px]">
            {health && (
              <span className="hidden items-center gap-1.5 rounded-full border border-slate-800 bg-obsidian-950 px-2.5 py-1 text-slate-300 sm:inline-flex">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    health.database_connected ? "bg-emerald-400" : "bg-rose-400"
                  }`}
                />
                DB: {health.database_dialect.toUpperCase()}
              </span>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          {workspaceError && (
            <div className="mx-auto mb-4 max-w-5xl rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              {workspaceError}
            </div>
          )}
          {renderCentralWorkspace()}
        </main>
      </div>

      {/* Desktop Right Telemetry Panel */}
      <div className="hidden xl:block">
        <RightPanel
          activeProject={activeProject}
          recentActivity={recentActivity}
          aiStatus={aiStatus}
          onUpdateStatus={(id, status) => handleSaveProject(id, { status })}
          onAddComponent={handleAddComponent}
          onRemoveComponent={handleRemoveComponent}
          onOpenProjectWorkspace={() => setActiveSection("project_workspace")}
        />
      </div>

      <NewProjectModal
        open={newProjectOpen}
        initialDescription={prefillDescription}
        onClose={() => setNewProjectOpen(false)}
        onCreate={handleCreateProject}
      />
    </div>
  );
};

export const App: React.FC = () => {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-obsidian-950 text-slate-300">
        <div className="flex items-center gap-2.5 text-sm">
          <Loader2 className="h-5 w-5 animate-spin text-gold-400" />
          Initializing BARBARIK AI Workspace...
        </div>
      </div>
    );
  }

  return user ? <DashboardShell /> : <AuthScreen />;
};

export default App;
