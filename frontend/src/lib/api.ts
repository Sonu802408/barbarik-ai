import type {
  AIGenerateResponse,
  AIProviderStatus,
  AgentPlanStep,
  AgentToolEvent,
  CadCapabilities,
  CadDesign,
  CadScene,
  CadVersion,
  CalculationResponse,
  ChatActionType,
  ChatMessage,
  ChatSendResponse,
  CircuitDesign,
  CompanionProfileState,
  ConversationDetail,
  ConversationListResponse,
  ConversationSummary,
  DatasheetDocument,
  ElectronicComponent,
  ExpertiseLevel,
  GadgetAnalysis,
  GadgetAnalysisListResponse,
  HealthStatus,
  ImageAttachmentInput,
  KnowledgeEntry,
  KnowledgeListResponse,
  MemoryType,
  ModuleRegistryResponse,
  PcbCapabilities,
  PhonePasswordResetRequestResponse,
  ProjectComponent,
  ProjectDetail,
  ProjectFileItem,
  ProjectFileListResponse,
  ProjectHistoryEntry,
  ProjectListResponse,
  ProjectMemory,
  ProjectMemoryListResponse,
  ProjectStatus,
  RoadmapStageItem,
  TokenResponse,
  User,
  WorkspaceFilesResponse,
} from "../types";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ||
  "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    details: Record<string, unknown> = {}
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const TOKEN_STORAGE_KEY = "barbarik_access_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  authenticated = true
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (authenticated) {
    const token = getStoredToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let payload: { message?: string; detail?: string; code?: string; details?: Record<string, unknown> } = {};
    try {
      payload = await response.json();
    } catch {
      // fallback for non-JSON error bodies
    }
    const msg =
      payload.message ||
      (typeof payload.detail === "string" ? payload.detail : undefined) ||
      `Request failed with HTTP ${response.status}`;
    throw new ApiError(msg, response.status, payload.code || "HTTP_ERROR", payload.details || {});
  }

  return (await response.json()) as T;
}

export const api = {
  getHealth: () => request<HealthStatus>("/health", {}, false),

  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    organization?: string;
    phone_number?: string;
  }) =>
    request<TokenResponse>(
      "/auth/register",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>(
      "/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  me: () => request<User>("/auth/me"),

  updatePhoneNumber: (phone_number: string | null) =>
    request<User>("/auth/me/phone", {
      method: "PATCH",
      body: JSON.stringify({ phone_number }),
    }),

  requestPhonePasswordReset: (payload: { phone_number: string; email?: string }) =>
    request<PhonePasswordResetRequestResponse>(
      "/auth/password-reset/request",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  confirmPhonePasswordReset: (payload: {
    phone_number: string;
    code: string;
    new_password: string;
  }) =>
    request<{ message: string }>(
      "/auth/password-reset/confirm",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  listProjects: (params?: { category?: string; status?: string; search?: string }) => {
    const searchParams = new URLSearchParams();
    if (params?.category) searchParams.set("category", params.category);
    if (params?.status) searchParams.set("status", params.status);
    if (params?.search) searchParams.set("search", params.search);
    const qs = searchParams.toString();
    return request<ProjectListResponse>(`/projects${qs ? `?${qs}` : ""}`);
  },

  createProject: (payload: {
    name: string;
    description: string;
    category: string;
    status?: ProjectStatus;
    specifications_json?: Record<string, unknown>;
  }) =>
    request<ProjectDetail>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getProject: (projectId: string) => request<ProjectDetail>(`/projects/${projectId}`),

  updateProject: (
    projectId: string,
    payload: Partial<{
      name: string;
      description: string;
      category: string;
      status: ProjectStatus;
      specifications_json: Record<string, unknown>;
      architecture_json: Record<string, unknown>;
      cad_metadata_json: Record<string, unknown>;
      electronics_json: Record<string, unknown>;
      simulation_summary_json: Record<string, unknown>;
      bom_summary_json: Record<string, unknown>;
      documentation_json: Record<string, unknown>;
    }>
  ) =>
    request<ProjectDetail>(`/projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteProject: (projectId: string) =>
    request<{ message: string }>(`/projects/${projectId}`, { method: "DELETE" }),

  addComponent: (
    projectId: string,
    payload: {
      name: string;
      part_number?: string;
      subsystem: string;
      quantity: number;
      notes: string;
    }
  ) =>
    request<ProjectComponent>(`/projects/${projectId}/components`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteComponent: (projectId: string, componentId: string) =>
    request<{ message: string }>(`/projects/${projectId}/components/${componentId}`, {
      method: "DELETE",
    }),

  getRecentActivity: (limit = 15) =>
    request<ProjectHistoryEntry[]>(`/projects/activity/recent?limit=${limit}`),

  listProjectFiles: (projectId: string) =>
    request<ProjectFileListResponse>(`/projects/${projectId}/files`),

  uploadProjectFile: (projectId: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<ProjectFileItem>(`/projects/${projectId}/files`, {
      method: "POST",
      body: formData,
    });
  },

  downloadProjectFile: async (projectId: string, fileId: string, filename: string) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/projects/${projectId}/files/${fileId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new ApiError("Failed to download file.", res.status);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  deleteProjectFile: (projectId: string, fileId: string) =>
    request<{ message: string }>(`/projects/${projectId}/files/${fileId}`, {
      method: "DELETE",
    }),

  getAIStatus: () => request<AIProviderStatus>("/ai/status"),

  updateAIConfig: (payload: {
    provider: string;
    model?: string;
    api_key?: string;
    ollama_base_url?: string;
  }) =>
    request<AIProviderStatus>("/ai/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  generateAI: (payload: {
    prompt: string;
    project_id?: string;
    system_prompt?: string;
    temperature?: number;
    max_tokens?: number;
  }) =>
    request<AIGenerateResponse>("/ai/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listModules: () => request<ModuleRegistryResponse>("/modules"),

  listConversations: (params?: { project_id?: string; search?: string }) => {
    const sp = new URLSearchParams();
    if (params?.project_id) sp.set("project_id", params.project_id);
    if (params?.search) sp.set("search", params.search);
    const qs = sp.toString();
    return request<ConversationListResponse>(`/chat/conversations${qs ? `?${qs}` : ""}`);
  },

  createConversation: (payload: {
    title?: string;
    project_id?: string | null;
    expertise_level?: ExpertiseLevel;
  }) =>
    request<ConversationDetail>("/chat/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getConversation: (conversationId: string) =>
    request<ConversationDetail>(`/chat/conversations/${conversationId}`),

  updateConversation: (
    conversationId: string,
    payload: Partial<{
      title: string;
      project_id: string | null;
      expertise_level: ExpertiseLevel;
    }>
  ) =>
    request<ConversationSummary>(`/chat/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteConversation: (conversationId: string) =>
    request<{ message: string }>(`/chat/conversations/${conversationId}`, {
      method: "DELETE",
    }),

  clearConversationMessages: (conversationId: string) =>
    request<ConversationDetail>(`/chat/conversations/${conversationId}/messages`, {
      method: "DELETE",
    }),

  sendConversationMessage: (
    conversationId: string,
    payload: {
      content: string;
      action_type?: ChatActionType;
      target_text?: string;
    }
  ) =>
    request<ChatSendResponse>(`/chat/conversations/${conversationId}/messages`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  streamConversationMessage: async (
    conversationId: string,
    payload: {
      content: string;
      action_type?: ChatActionType;
      target_text?: string;
      agent_mode?: boolean;
      attachments?: ImageAttachmentInput[];
    },
    handlers: {
      signal: AbortSignal;
      onUserMessage?: (msg: ChatMessage) => void;
      onStatus?: (message: string) => void;
      onPlan?: (steps: AgentPlanStep[]) => void;
      onToolCall?: (call: AgentToolEvent) => void;
      onToolResult?: (result: AgentToolEvent) => void;
      onToken?: (delta: string) => void;
      onDone?: (msg: ChatMessage) => void;
      onError?: (err: { code: string; message: string; details?: Record<string, unknown> }) => void;
    }
  ) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/chat/conversations/${conversationId}/stream`, {
      method: "POST",
      signal: handlers.signal,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      let body: { message?: string; detail?: string; code?: string; details?: Record<string, unknown> } = {};
      try {
        body = await res.json();
      } catch {
        // ignore parse failure
      }
      throw new ApiError(
        body.message || (typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`),
        res.status,
        body.code || "HTTP_ERROR",
        body.details || {}
      );
    }

    if (!res.body) {
      throw new ApiError("Streaming response body is unavailable.", 500, "STREAM_UNAVAILABLE");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    const dispatchBlock = (block: string) => {
      const lines = block.split("\n");
      let eventType = "message";
      let dataStr = "";
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }
      if (!dataStr) return;
      try {
        const parsed = JSON.parse(dataStr);
        if (eventType === "user_message") handlers.onUserMessage?.(parsed as ChatMessage);
        else if (eventType === "status") handlers.onStatus?.(String(parsed.message || ""));
        else if (eventType === "plan") handlers.onPlan?.((parsed.steps || []) as AgentPlanStep[]);
        else if (eventType === "tool_call") handlers.onToolCall?.(parsed as AgentToolEvent);
        else if (eventType === "tool_result") handlers.onToolResult?.(parsed as AgentToolEvent);
        else if (eventType === "token") handlers.onToken?.(String(parsed.delta || ""));
        else if (eventType === "done") handlers.onDone?.(parsed as ChatMessage);
        else if (eventType === "error") handlers.onError?.(parsed);
      } catch {
        // ignore malformed partial chunk
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        if (block.trim()) dispatchBlock(block);
      }
    }
    if (buffer.trim()) {
      dispatchBlock(buffer);
    }
  },

  regenerateLastResponse: (conversationId: string) =>
    request<ChatSendResponse>(`/chat/conversations/${conversationId}/regenerate`, {
      method: "POST",
    }),

  runStructuredAnalysis: (conversationId: string, ideaPrompt: string) =>
    request<ChatSendResponse>(`/chat/conversations/${conversationId}/analyze`, {
      method: "POST",
      body: JSON.stringify({ idea_prompt: ideaPrompt }),
    }),

  listWorkspaceFiles: (workspaceId: string) =>
    request<WorkspaceFilesResponse>(`/chat/workspaces/${workspaceId}/files`),

  readWorkspaceFile: (workspaceId: string, filePath: string) =>
    request<{ path: string; raw_content: string; total_lines: number }>(
      `/chat/workspaces/${workspaceId}/files/${filePath}`
    ),

  getWorkspacePreviewUrl: (workspaceId: string, previewToken: string, filePath = "index.html") =>
    `${API_BASE}/chat/workspaces/${workspaceId}/preview/${filePath}?token=${encodeURIComponent(
      previewToken
    )}`,

  fetchWorkspaceAssetBuffer: async (
    workspaceId: string,
    filePath: string,
    previewToken?: string | null
  ): Promise<ArrayBuffer> => {
    const encodedPath = filePath
      .split("/")
      .map((seg) => encodeURIComponent(seg))
      .join("/");
    const tokenQuery = previewToken ? `?token=${encodeURIComponent(previewToken)}` : "";
    const headers = new Headers();
    const authToken = getStoredToken();
    if (authToken) {
      headers.set("Authorization", `Bearer ${authToken}`);
    }
    const resp = await fetch(
      `${API_BASE}/chat/workspaces/${workspaceId}/preview/${encodedPath}${tokenQuery}`,
      { headers }
    );
    if (!resp.ok) {
      throw new ApiError(`Failed to load 3D asset (${resp.status})`, resp.status);
    }
    return await resp.arrayBuffer();
  },

  getCompanionProfile: () => request<CompanionProfileState>("/companion/profile"),

  addCompanionRelationship: (payload: {
    person_name: string;
    relation_role: string;
    how_to_address?: string;
    notes?: string;
  }) =>
    request<{ id: string; person_name: string; relation_role: string }>(
      "/companion/relationships",
      { method: "POST", body: JSON.stringify(payload) }
    ),

  deleteCompanionRelationship: (relId: string) =>
    request<void>(`/companion/relationships/${relId}`, { method: "DELETE" }),

  addCompanionLesson: (lesson: string) =>
    request<CompanionProfileState>("/companion/lessons", {
      method: "POST",
      body: JSON.stringify({ lesson }),
    }),

  listProjectMemories: (
    projectId: string,
    params?: { memory_type?: string; search?: string }
  ) => {
    const sp = new URLSearchParams();
    if (params?.memory_type) sp.set("memory_type", params.memory_type);
    if (params?.search) sp.set("search", params.search);
    const qs = sp.toString();
    return request<ProjectMemoryListResponse>(
      `/projects/${projectId}/memories${qs ? `?${qs}` : ""}`
    );
  },

  createProjectMemory: (
    projectId: string,
    payload: {
      memory_type: MemoryType;
      title: string;
      content: string;
      importance?: number;
      tags?: string[];
      source_conversation_id?: string;
      source_message_id?: string;
    }
  ) =>
    request<ProjectMemory>(`/projects/${projectId}/memories`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateProjectMemory: (
    projectId: string,
    memoryId: string,
    payload: Partial<{
      memory_type: MemoryType;
      title: string;
      content: string;
      importance: number;
      tags: string[];
    }>
  ) =>
    request<ProjectMemory>(`/projects/${projectId}/memories/${memoryId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteProjectMemory: (projectId: string, memoryId: string) =>
    request<{ message: string }>(`/projects/${projectId}/memories/${memoryId}`, {
      method: "DELETE",
    }),

  extractProjectMemories: (
    projectId: string,
    payload: {
      text: string;
      source_conversation_id?: string;
      source_message_id?: string;
      auto_save?: boolean;
    }
  ) =>
    request<{ extracted: unknown[]; saved: ProjectMemory[] }>(
      `/projects/${projectId}/memories/extract`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  analyzeGadgetConcept: (payload: {
    title?: string;
    idea_prompt: string;
    project_id?: string;
    reference_product?: string;
    requirements_overrides?: Record<string, unknown>;
    attachments?: ImageAttachmentInput[];
    project_file_ids?: string[];
  }) =>
    request<GadgetAnalysis>("/gadget-engine/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listGadgetAnalyses: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return request<GadgetAnalysisListResponse>(`/gadget-engine/analyses${qs}`);
  },

  getGadgetAnalysis: (analysisId: string) =>
    request<GadgetAnalysis>(`/gadget-engine/analyses/${analysisId}`),

  updateGadgetRequirements: (
    analysisId: string,
    payload: { requirements_json: Record<string, unknown>; reanalyze: boolean }
  ) =>
    request<GadgetAnalysis>(`/gadget-engine/analyses/${analysisId}/requirements`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  compareGadgetAlternatives: (
    analysisId: string,
    payload: { criteria: string; extra_options?: string[] }
  ) =>
    request<GadgetAnalysis>(`/gadget-engine/analyses/${analysisId}/compare`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateGadgetRoadmap: (analysisId: string, stages: RoadmapStageItem[]) =>
    request<GadgetAnalysis>(`/gadget-engine/analyses/${analysisId}/roadmap`, {
      method: "PATCH",
      body: JSON.stringify({ stages }),
    }),

  createProjectFromAnalysis: (
    analysisId: string,
    payload: { name?: string; category?: string; include_preliminary_components?: boolean }
  ) =>
    request<ProjectDetail>(`/gadget-engine/analyses/${analysisId}/create-project`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  followUpGadgetChat: (analysisId: string, content: string) =>
    request<ChatSendResponse>(`/gadget-engine/analyses/${analysisId}/follow-up`, {
      method: "POST",
      body: JSON.stringify({ content }),
    }),

  listEngineeringKnowledge: (params?: {
    entry_type?: string;
    domain?: string;
    search?: string;
  }) => {
    const sp = new URLSearchParams();
    if (params?.entry_type) sp.set("entry_type", params.entry_type);
    if (params?.domain) sp.set("domain", params.domain);
    if (params?.search) sp.set("search", params.search);
    const qs = sp.toString();
    return request<KnowledgeListResponse>(`/gadget-engine/knowledge${qs ? `?${qs}` : ""}`);
  },

  createEngineeringKnowledge: (payload: {
    entry_type: string;
    name: string;
    domain: string;
    summary: string;
    specs_json?: Record<string, unknown>;
    applicable_domains?: string[];
    source_reference: string;
    tags?: string[];
  }) =>
    request<KnowledgeEntry>("/gadget-engine/knowledge", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getCadCapabilities: () => request<CadCapabilities>("/cad/capabilities"),

  listCadDesigns: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return request<{ items: CadDesign[]; total: number }>(`/cad/designs${qs}`);
  },

  createCadDesign: (payload: {
    name: string;
    description?: string;
    project_id?: string;
    scene_json?: Partial<CadScene>;
    commit_note?: string;
  }) =>
    request<CadDesign>("/cad/designs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateCadDesign: (
    designId: string,
    payload: {
      name?: string;
      description?: string;
      project_id?: string;
      scene_json?: CadScene;
      create_version_snapshot?: boolean;
      commit_note?: string;
    }
  ) =>
    request<CadDesign>(`/cad/designs/${designId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  duplicateCadDesign: (designId: string, payload: { name?: string; project_id?: string }) =>
    request<CadDesign>(`/cad/designs/${designId}/duplicate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCadVersions: (designId: string) => request<CadVersion[]>(`/cad/designs/${designId}/versions`),

  createCadVersion: (designId: string, commit_note: string) =>
    request<CadVersion>(`/cad/designs/${designId}/versions`, {
      method: "POST",
      body: JSON.stringify({ commit_note }),
    }),

  restoreCadVersion: (designId: string, versionId: string) =>
    request<CadDesign>(`/cad/designs/${designId}/versions/${versionId}/restore`, {
      method: "POST",
    }),

  analyzeCadDesign: (designId: string) =>
    request<CadDesign>(`/cad/designs/${designId}/analyze`, { method: "POST" }),

  generateCadDesign: (payload: {
    mode: string;
    prompt: string;
    name?: string;
    project_id?: string;
    base_design_id?: string;
    params?: Record<string, unknown>;
    image_base64?: string;
    image_mime_type?: string;
  }) =>
    request<CadDesign>("/cad/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  saveCadExportToProject: (designId: string, format: string, explode_factor = 0) =>
    request<ProjectFileItem>(`/cad/designs/${designId}/export`, {
      method: "POST",
      body: JSON.stringify({ format, save_to_project: true, explode_factor }),
    }),

  downloadCadExport: async (designId: string, format: string, explode_factor = 0) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/cad/designs/${designId}/export`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ format, save_to_project: false, explode_factor }),
    });
    if (!res.ok) {
      let msg = `Export failed (HTTP ${res.status})`;
      try {
        const err = await res.json();
        if (err.message) msg = err.message;
      } catch {
        // ignore
      }
      throw new ApiError(msg, res.status);
    }
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `barbarik_design.${format}`;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  listElectronicComponents: (params?: { category?: string; search?: string }) => {
    const sp = new URLSearchParams();
    if (params?.category) sp.set("category", params.category);
    if (params?.search) sp.set("search", params.search);
    const qs = sp.toString();
    return request<{ items: ElectronicComponent[]; total: number; categories: string[] }>(
      `/electronics/components${qs ? `?${qs}` : ""}`
    );
  },

  createElectronicComponent: (payload: Record<string, unknown>) =>
    request<ElectronicComponent>("/electronics/components", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runElectricalCalculation: (calculator: string, inputs: Record<string, unknown>) =>
    request<CalculationResponse>("/electronics/calculate", {
      method: "POST",
      body: JSON.stringify({ calculator, inputs }),
    }),

  analyzePowerSafety: (payload: Record<string, unknown>) =>
    request<Record<string, unknown>>("/electronics/power-safety", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCircuits: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return request<{ items: CircuitDesign[]; total: number }>(`/electronics/circuits${qs}`);
  },

  createCircuit: (payload: {
    name: string;
    description?: string;
    project_id?: string;
    schematic_json?: Record<string, unknown>;
    pcb_json?: Record<string, unknown>;
  }) =>
    request<CircuitDesign>("/electronics/circuits", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateCircuit: (
    circuitId: string,
    payload: {
      name?: string;
      description?: string;
      schematic_json?: Record<string, unknown>;
      pcb_json?: Record<string, unknown>;
      power_safety_json?: Record<string, unknown>;
    }
  ) =>
    request<CircuitDesign>(`/electronics/circuits/${circuitId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  runCircuitErc: (circuitId: string) =>
    request<CircuitDesign>(`/electronics/circuits/${circuitId}/erc`, { method: "POST" }),

  generateCircuitWithAi: (payload: {
    prompt: string;
    name?: string;
    project_id?: string;
    supply_voltage_v?: number;
  }) =>
    request<Record<string, unknown>>("/electronics/circuits/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateWiringDiagram: (payload: {
    board_type: string;
    target_devices: string;
    project_id?: string;
  }) =>
    request<Record<string, unknown>>("/electronics/wiring-diagram", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadDatasheet: (file: File, projectId?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (projectId) form.append("project_id", projectId);
    return request<DatasheetDocument>("/electronics/datasheets/upload", {
      method: "POST",
      body: form,
    });
  },

  listDatasheets: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return request<{ items: DatasheetDocument[]; total: number }>(`/electronics/datasheets${qs}`);
  },

  getPcbCapabilities: () => request<PcbCapabilities>("/pcb/capabilities"),

  syncSchematicToPcb: (circuitId: string) =>
    request<CircuitDesign>(`/pcb/circuits/${circuitId}/sync-from-schematic`, { method: "POST" }),

  updatePcbLayout: (circuitId: string, pcb_json: Record<string, unknown>) =>
    request<CircuitDesign>(`/pcb/circuits/${circuitId}/layout`, {
      method: "PATCH",
      body: JSON.stringify({ pcb_json }),
    }),

  runPcbDrc: (circuitId: string) =>
    request<CircuitDesign>(`/pcb/circuits/${circuitId}/drc`, { method: "POST" }),

  savePcbExportToProject: (circuitId: string, format: string) =>
    request<ProjectFileItem>(`/pcb/circuits/${circuitId}/export`, {
      method: "POST",
      body: JSON.stringify({ format, save_to_project: true }),
    }),

  downloadPcbExport: async (circuitId: string, format: string) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/pcb/circuits/${circuitId}/export`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ format, save_to_project: false }),
    });
    if (!res.ok) {
      let msg = `Export failed (HTTP ${res.status})`;
      try {
        const err = await res.json();
        if (err.message) msg = err.message;
      } catch {
        // ignore
      }
      throw new ApiError(msg, res.status);
    }
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `barbarik_pcb.${format}`;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  getSimulationCapabilities: () =>
    request<import("../types").SimulationCapabilities>("/simulations/capabilities"),

  listSimulationRuns: (params?: { project_id?: string; domain?: string; status_filter?: string }) => {
    const sp = new URLSearchParams();
    if (params?.project_id) sp.set("project_id", params.project_id);
    if (params?.domain) sp.set("domain", params.domain);
    if (params?.status_filter) sp.set("status_filter", params.status_filter);
    const qs = sp.toString();
    return request<{ items: import("../types").SimulationRun[]; total: number }>(
      `/simulations/runs${qs ? `?${qs}` : ""}`
    );
  },

  createAndRunSimulation: (
    payload: {
      name: string;
      domain: import("../types").SimulationDomain;
      simulation_type: string;
      requested_engine?: string;
      project_id?: string | null;
      cad_design_id?: string | null;
      circuit_design_id?: string | null;
      inputs_json: Record<string, unknown>;
    },
    signal?: AbortSignal
  ) =>
    request<import("../types").SimulationRun>("/simulations/runs", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),

  cancelSimulationRun: (runId: string) =>
    request<import("../types").SimulationRun>(`/simulations/runs/${runId}/cancel`, {
      method: "POST",
    }),

  deleteSimulationRun: (runId: string) =>
    request<void>(`/simulations/runs/${runId}`, { method: "DELETE" }),

  compareSimulationRuns: (payload: { run_ids: string[]; include_ai_summary?: boolean }) =>
    request<import("../types").SimulationCompareResult>("/simulations/runs/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  saveSimulationArtifactToProject: (runId: string, format: string) =>
    request<ProjectFileItem>(`/simulations/runs/${runId}/export`, {
      method: "POST",
      body: JSON.stringify({ format, save_to_project: true }),
    }),

  downloadSimulationArtifact: async (runId: string, format: string) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/simulations/runs/${runId}/export`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ format, save_to_project: false }),
    });
    if (!res.ok) {
      let msg = `Export failed (HTTP ${res.status})`;
      try {
        const err = await res.json();
        if (err.message) msg = err.message;
      } catch {
        // ignore
      }
      throw new ApiError(msg, res.status);
    }
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `simulation.${format}`;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  aiRecommendSimulation: (payload: {
    project_id?: string;
    goal: string;
    proposed_domain?: string;
    proposed_simulation_type?: string;
    proposed_inputs?: Record<string, unknown>;
  }) =>
    request<{ recommendation: string; provider: string; model: string }>("/simulations/ai/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  aiExplainSimulation: (payload: { run_id: string; question?: string }) =>
    request<{ explanation: string; run_id: string; provider: string; model: string }>(
      "/simulations/ai/explain",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  getFirmwareCapabilities: () =>
    request<import("../types").FirmwareCapabilities>("/firmware/capabilities"),

  listFirmwareProjects: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return request<{ items: import("../types").FirmwareProject[]; total: number }>(
      `/firmware/projects${qs}`
    );
  },

  createFirmwareProject: (payload: {
    name: string;
    description?: string;
    board_id: string;
    framework: string;
    project_id?: string | null;
    circuit_design_id?: string | null;
  }) =>
    request<import("../types").FirmwareProject>("/firmware/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateFirmwareProject: (fwId: string, payload: Record<string, unknown>) =>
    request<import("../types").FirmwareProject>(`/firmware/projects/${fwId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteFirmwareProject: (fwId: string) =>
    request<void>(`/firmware/projects/${fwId}`, { method: "DELETE" }),

  buildFirmwareProject: (fwId: string, strict_target_build = false) =>
    request<import("../types").FirmwareProject>(`/firmware/projects/${fwId}/build`, {
      method: "POST",
      body: JSON.stringify({ strict_target_build }),
    }),

  flashFirmwareDevice: (fwId: string, port_name: string) =>
    request<{ flashed: boolean }>(`/firmware/projects/${fwId}/flash`, {
      method: "POST",
      body: JSON.stringify({ port_name }),
    }),

  configureFirmwareComm: (
    fwId: string,
    payload: { protocol: string; target?: string; payload?: string }
  ) =>
    request<import("../types").FirmwareProject>(`/firmware/projects/${fwId}/communication`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateCompanionApp: (
    fwId: string,
    payload: { app_platform: string; device_name: string; features?: string[] }
  ) =>
    request<import("../types").FirmwareProject>(`/firmware/projects/${fwId}/companion-app`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  configureTinyml: (
    fwId: string,
    payload: {
      task_type: string;
      quantization: string;
      input_features: number;
      num_classes: number;
      sample_rate_hz?: number;
      model_params_k: number;
    }
  ) =>
    request<import("../types").FirmwareProject>(`/firmware/projects/${fwId}/tinyml`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createFirmwareRelease: (
    fwId: string,
    payload: { version: string; changelog: string; signing_secret: string }
  ) =>
    request<import("../types").FirmwareRelease>(`/firmware/projects/${fwId}/releases`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listFirmwareReleases: (fwId: string) =>
    request<import("../types").FirmwareRelease[]>(`/firmware/projects/${fwId}/releases`),

  verifyOtaRelease: (fwId: string, release_id: string, signing_secret: string) =>
    request<{ signature_valid: boolean; status: string; sha256: string }>(
      `/firmware/projects/${fwId}/ota/verify`,
      {
        method: "POST",
        body: JSON.stringify({ release_id, signing_secret }),
      }
    ),

  updateOtaDeviceConfig: (
    fwId: string,
    payload: {
      device_id?: string;
      hardware_uid?: string;
      current_slot?: string;
      device_status?: string;
      rollout_channel?: string;
      device_config?: Record<string, unknown>;
      log_message?: string;
    }
  ) =>
    request<import("../types").FirmwareProject>(`/firmware/projects/${fwId}/ota/device-config`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runLocalFirmwareDiagnostics: (
    fwId: string,
    payload: { serial_logs?: string; compiler_errors?: string }
  ) =>
    request<import("../types").FirmwareLocalDiagnostics>(
      `/firmware/projects/${fwId}/diagnostics`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  saveFirmwareArtifactToProject: (fwId: string, format: string, file_path?: string) =>
    request<ProjectFileItem>(`/firmware/projects/${fwId}/export`, {
      method: "POST",
      body: JSON.stringify({ format, file_path, save_to_project: true }),
    }),

  downloadFirmwareArtifact: async (fwId: string, format: string, file_path?: string) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/firmware/projects/${fwId}/export`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ format, file_path, save_to_project: false }),
    });
    if (!res.ok) throw new ApiError(`Export failed (HTTP ${res.status})`, res.status);
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `firmware_export.${format}`;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  aiGenerateFirmware: (payload: {
    firmware_project_id?: string;
    project_id?: string;
    board_id: string;
    framework: string;
    target_kind: string;
    requirements: string;
  }) =>
    request<{
      generated: string;
      provider: string;
      model: string;
      board: string;
      suggested_files?: import("../types").FirmwareFileEntry[];
    }>("/firmware/ai/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  aiDebugFirmware: (payload: {
    firmware_project_id?: string;
    question: string;
    serial_logs?: string;
    compiler_errors?: string;
  }) =>
    request<{ diagnosis: string; provider: string; model: string }>("/firmware/ai/debug", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getManufacturingCapabilities: () =>
    request<import("../types").ManufacturingCapabilities>("/manufacturing/capabilities"),

  listSuppliers: (params?: { search?: string; category?: string; verified_only?: boolean }) => {
    const sp = new URLSearchParams();
    if (params?.search) sp.set("search", params.search);
    if (params?.category) sp.set("category", params.category);
    if (params?.verified_only) sp.set("verified_only", "true");
    const qs = sp.toString();
    return request<import("../types").SupplierCatalogItem[]>(`/manufacturing/suppliers${qs ? `?${qs}` : ""}`);
  },

  createSupplierItem: (payload: Record<string, unknown>) =>
    request<import("../types").SupplierCatalogItem>("/manufacturing/suppliers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateSupplierItem: (itemId: string, payload: Record<string, unknown>) =>
    request<import("../types").SupplierCatalogItem>(`/manufacturing/suppliers/${itemId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteSupplierItem: (itemId: string) =>
    request<void>(`/manufacturing/suppliers/${itemId}`, { method: "DELETE" }),

  syncManufacturingSuppliers: (planId: string) =>
    request<import("../types").ManufacturingPlan>(`/manufacturing/plans/${planId}/sync-suppliers`, {
      method: "POST",
    }),

  listManufacturingPlans: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return request<{ items: import("../types").ManufacturingPlan[]; total: number }>(
      `/manufacturing/plans${qs}`
    );
  },

  createManufacturingPlan: (payload: Record<string, unknown>) =>
    request<import("../types").ManufacturingPlan>("/manufacturing/plans", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateManufacturingPlan: (planId: string, payload: Record<string, unknown>) =>
    request<import("../types").ManufacturingPlan>(`/manufacturing/plans/${planId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteManufacturingPlan: (planId: string) =>
    request<void>(`/manufacturing/plans/${planId}`, { method: "DELETE" }),

  run3dPrintSlice: (planId: string, payload: Record<string, unknown>) =>
    request<import("../types").ManufacturingPlan>(`/manufacturing/plans/${planId}/print-3d`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  saveManufacturingExportToProject: (planId: string, format: string) =>
    request<ProjectFileItem>(`/manufacturing/plans/${planId}/export`, {
      method: "POST",
      body: JSON.stringify({ format, save_to_project: true }),
    }),

  downloadManufacturingExport: async (planId: string, format: string) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/manufacturing/plans/${planId}/export`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ format, save_to_project: false }),
    });
    if (!res.ok) throw new ApiError(`Export failed (HTTP ${res.status})`, res.status);
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `manufacturing.${format}`;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  listAgentDefinitions: () =>
    request<import("../types").AgentDefinition[]>("/agents/definitions"),

  listAgentRuns: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return request<import("../types").AgentWorkflowRun[]>(`/agents/runs${qs}`);
  },

  startAgentWorkflow: (payload: {
    project_id: string;
    goal: string;
    archetype: string;
    constraints?: Record<string, unknown>;
    use_ai_enrichment?: boolean;
    max_retries?: number;
    timeout_seconds?: number;
    save_decisions_to_memory?: boolean;
  }) =>
    request<import("../types").AgentWorkflowRunDetail>("/agents/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAgentRun: (runId: string) =>
    request<import("../types").AgentWorkflowRunDetail>(`/agents/runs/${runId}`),

  cancelAgentRun: (runId: string) =>
    request<import("../types").AgentWorkflowRunDetail>(`/agents/runs/${runId}/cancel`, {
      method: "POST",
    }),

  requestAgentApproval: (
    runId: string,
    payload: {
      agent_id: string;
      action_type: string;
      title: string;
      description?: string;
      payload?: Record<string, unknown>;
    }
  ) =>
    request<import("../types").AgentApprovalItem>(`/agents/runs/${runId}/request-approval`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  decideAgentApproval: (
    approvalId: string,
    payload: { decision: "approved" | "rejected"; decision_note?: string }
  ) =>
    request<import("../types").AgentApprovalItem>(`/agents/approvals/${approvalId}/decide`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getProjectDashboard: (projectId: string) =>
    request<import("../types").ProjectDashboard>(`/projects/${projectId}/dashboard`),

  updateWorkflowStage: (
    projectId: string,
    payload: { stage_id: string; status: string; note?: string }
  ) =>
    request<import("../types").ProjectDashboard>(`/projects/${projectId}/workflow-stage`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  createProjectCheckpoint: (projectId: string, label: string) =>
    request<import("../types").ProjectCheckpoint>(`/projects/${projectId}/checkpoints`, {
      method: "POST",
      body: JSON.stringify({ label }),
    }),

  restoreProjectCheckpoint: (projectId: string, checkpointId: string) =>
    request<import("../types").ProjectDashboard>(
      `/projects/${projectId}/checkpoints/${checkpointId}/restore`,
      { method: "POST" }
    ),

  exportProjectBundle: (projectId: string) =>
    request<Record<string, unknown>>(`/projects/${projectId}/export-bundle`),

  importProjectBundle: (bundle: Record<string, unknown>) =>
    request<import("../types").ProjectDashboard>("/projects/import-bundle", {
      method: "POST",
      body: JSON.stringify(bundle),
    }),

  getSystemMonitoring: () =>
    request<import("../types").SystemMonitoringReport>("/system/monitoring"),

  exportSystemBackup: () =>
    request<Record<string, unknown>>("/system/backup"),

  cleanupSystemStorage: () =>
    request<{ cleaned_files: number; reclaimed_bytes: number }>("/system/storage-cleanup", {
      method: "POST",
    }),

  fetchYouTubeMetadata: (urls: string[]) =>
    request<{
      items: Array<{
        video_id: string;
        url: string;
        embed_url: string;
        thumbnail_url: string;
        title: string;
        author: string;
      }>;
    }>("/video-studio/metadata", {
      method: "POST",
      body: JSON.stringify({ urls }),
    }),

  exportVideoCutScript: (project: Record<string, unknown>, platform: "windows" | "unix" = "windows") =>
    request<{ filename: string; script: string }>("/video-studio/export-script", {
      method: "POST",
      body: JSON.stringify({ project, platform }),
    }),
};
