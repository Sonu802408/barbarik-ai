import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Compass,
  Cpu,
  FolderPlus,
  GitCompare,
  ImagePlus,
  Layers,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  Plus,
  RefreshCw,
  Save,
  Search,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
} from "lucide-react";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import { api, ApiError } from "../lib/api";
import { GADGET_CATEGORIES } from "../lib/constants";
import type {
  AIProviderStatus,
  ChatMessage,
  GadgetAnalysis,
  ImageAttachmentInput,
  KnowledgeEntry,
  ProjectDetail,
  ProjectFileItem,
  RoadmapStageItem,
  RoadmapStageStatus,
} from "../types";

type EngineTab = "idea" | "requirements" | "breakdown" | "roadmap" | "followup" | "knowledge";

interface UniversalGadgetEngineViewProps {
  aiStatus: AIProviderStatus | null;
  activeProject: ProjectDetail | null;
  initialTab?: EngineTab;
  onProjectGenerated: (project: ProjectDetail) => Promise<void>;
  onProjectUpdated?: () => Promise<void>;
}

const REQUIREMENT_FIELDS: Array<[string, string, string]> = [
  ["purpose", "Purpose (What it does)", "Core function of the gadget"],
  ["problem_solved", "Problem Solved", "Pain point or gap addressed"],
  ["target_users", "Target Users", "e.g., Field technicians, runners, home owners"],
  ["operating_environment", "Operating Environment", "e.g., Indoor, IP67 outdoor rain, -10°C to 45°C"],
  ["size_weight", "Size & Weight", "e.g., Pocket-sized <120g, wrist-worn"],
  ["power", "Power Requirements", "e.g., USB-C rechargeable 7-day battery or 24V DC"],
  ["connectivity", "Connectivity", "e.g., BLE 5.3, Wi-Fi, Matter, offline-only"],
  ["performance", "Performance Targets", "e.g., 100 Hz sampling, <50 ms latency"],
  ["budget", "Target Budget / BOM", "e.g., <$35 BOM at 1k units"],
  ["safety", "Safety Requirements", "e.g., IEC 62133 battery protection, low-voltage isolation"],
  ["portability", "Portability", "e.g., Handheld / Wearable / Fixed mount"],
  ["expected_lifetime", "Expected Lifetime", "e.g., 3+ years daily operation"],
  ["manufacturing_constraints", "Manufacturing Constraints", "e.g., 3D printable prototype -> injection molding"],
];

const BREAKDOWN_ORDER: Array<[string, string]> = [
  ["project_overview", "1. Project Overview"],
  ["problem_statement", "2. Problem Statement"],
  ["proposed_solution", "3. Proposed Solution"],
  ["functional_architecture", "4. Functional Architecture"],
  ["mechanical_architecture", "5. Mechanical Architecture"],
  ["electronics_architecture", "6. Electronics Architecture"],
  ["software_architecture", "7. Software Architecture"],
  ["ai_architecture", "8. AI Architecture"],
  ["power_architecture", "9. Power Architecture"],
  ["communication_architecture", "10. Communication Architecture"],
  ["component_categories", "11. Component Categories"],
  ["development_tools", "12. Development Tools"],
  ["estimated_budget", "13. Estimated Budget"],
  ["development_stages", "14. Development Stages"],
  ["testing_requirements", "15. Testing Requirements"],
  ["safety_considerations", "16. Safety Considerations"],
];

function formatDomainLabel(domain: string): string {
  return domain
    .split("_")
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join(" ");
}

function renderBreakdownValue(val: unknown): string {
  if (Array.isArray(val)) {
    return val.map((item) => `- ${typeof item === "object" ? JSON.stringify(item) : String(item)}`).join("\n");
  }
  if (val && typeof val === "object") {
    return Object.entries(val as Record<string, unknown>)
      .map(([k, v]) => `- **${k}**: ${Array.isArray(v) ? v.join(", ") : String(v)}`)
      .join("\n");
  }
  return String(val ?? "");
}

export const UniversalGadgetEngineView: React.FC<UniversalGadgetEngineViewProps> = ({
  aiStatus,
  activeProject,
  initialTab = "idea",
  onProjectGenerated,
  onProjectUpdated,
}) => {
  const [activeTab, setActiveTab] = useState<EngineTab>(initialTab);
  const [analyses, setAnalyses] = useState<GadgetAnalysis[]>([]);
  const [selected, setSelected] = useState<GadgetAnalysis | null>(null);
  const [loadingAnalyses, setLoadingAnalyses] = useState(true);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  // Idea Input State
  const [ideaTitle, setIdeaTitle] = useState("");
  const [ideaPrompt, setIdeaPrompt] = useState("");
  const [referenceProduct, setReferenceProduct] = useState("");
  const [showInitialReqs, setShowInitialReqs] = useState(false);
  const [initialReqs, setInitialReqs] = useState<Record<string, string>>({});
  const [attachments, setAttachments] = useState<ImageAttachmentInput[]>([]);
  const [projectFiles, setProjectFiles] = useState<ProjectFileItem[]>([]);
  const [selectedFileIds, setSelectedFileIds] = useState<string[]>([]);
  const [analyzing, setAnalyzing] = useState(false);

  // Voice Input State
  const [listening, setListening] = useState(false);
  const [voiceNote, setVoiceNote] = useState<string | null>(null);

  // Requirements Editor State
  const [editedReqs, setEditedReqs] = useState<Record<string, unknown>>({});
  const [savingReqs, setSavingReqs] = useState(false);

  // Alternatives & Roadmap State
  const [compareCriteria, setCompareCriteria] = useState(
    "cost, power efficiency, complexity, manufacturability, and time to prototype"
  );
  const [comparing, setComparing] = useState(false);
  const [savingRoadmap, setSavingRoadmap] = useState(false);

  // Project Generation State
  const [projectCategory, setProjectCategory] = useState("original_invention");
  const [creatingProject, setCreatingProject] = useState(false);

  // Follow-up Chat State
  const [followUpMessages, setFollowUpMessages] = useState<ChatMessage[]>([]);
  const [followUpInput, setFollowUpInput] = useState("");
  const [sendingFollowUp, setSendingFollowUp] = useState(false);

  // Knowledge Base State
  const [kbEntries, setKbEntries] = useState<KnowledgeEntry[]>([]);
  const [kbTypes, setKbTypes] = useState<string[]>([]);
  const [kbDomains, setKbDomains] = useState<string[]>([]);
  const [kbSearch, setKbSearch] = useState("");
  const [kbTypeFilter, setKbTypeFilter] = useState("");
  const [kbDomainFilter, setKbDomainFilter] = useState("");
  const [loadingKb, setLoadingKb] = useState(false);
  const [showAddKb, setShowAddKb] = useState(false);
  const [newKbName, setNewKbName] = useState("");
  const [newKbType, setNewKbType] = useState("technology");
  const [newKbDomain, setNewKbDomain] = useState("electronics");
  const [newKbSummary, setNewKbSummary] = useState("");
  const [newKbSource, setNewKbSource] = useState("");

  useEffect(() => {
    setActiveTab(initialTab);
  }, [initialTab]);

  const loadAnalyses = useCallback(async () => {
    setLoadingAnalyses(true);
    try {
      const res = await api.listGadgetAnalyses(activeProject?.id);
      setAnalyses(res.items);
      if (res.items.length > 0) {
        setSelected((prev) => res.items.find((a) => a.id === prev?.id) || res.items[0]);
      } else {
        setSelected(null);
      }
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to load gadget analyses.");
    } finally {
      setLoadingAnalyses(false);
    }
  }, [activeProject?.id]);

  useEffect(() => {
    loadAnalyses();
    if (activeProject?.id) {
      api
        .listProjectFiles(activeProject.id)
        .then((res) => setProjectFiles(res.items))
        .catch(() => setProjectFiles([]));
    } else {
      setProjectFiles([]);
      setSelectedFileIds([]);
    }
  }, [loadAnalyses, activeProject?.id]);

  useEffect(() => {
    if (selected) {
      setEditedReqs(selected.requirements_json || {});
      if (selected.conversation_id) {
        api
          .getConversation(selected.conversation_id)
          .then((conv) => setFollowUpMessages(conv.messages))
          .catch(() => setFollowUpMessages([]));
      } else {
        setFollowUpMessages([]);
      }
    }
  }, [selected?.id, selected?.revision]);

  const loadKnowledge = useCallback(async () => {
    setLoadingKb(true);
    try {
      const res = await api.listEngineeringKnowledge({
        entry_type: kbTypeFilter || undefined,
        domain: kbDomainFilter || undefined,
        search: kbSearch.trim() || undefined,
      });
      setKbEntries(res.items);
      setKbTypes(res.entry_types);
      setKbDomains(res.domains);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to load knowledge base.");
    } finally {
      setLoadingKb(false);
    }
  }, [kbTypeFilter, kbDomainFilter, kbSearch]);

  useEffect(() => {
    if (activeTab === "knowledge") {
      const timer = setTimeout(() => loadKnowledge(), 180);
      return () => clearTimeout(timer);
    }
  }, [activeTab, loadKnowledge]);

  const handleImageUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    setErrorBanner(null);

    const added: ImageAttachmentInput[] = [];
    for (const file of files.slice(0, 4 - attachments.length)) {
      if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
        setErrorBanner(`Unsupported image format '${file.name}'. Use PNG, JPEG, or WEBP.`);
        continue;
      }
      if (file.size > 4_000_000) {
        setErrorBanner(`Image '${file.name}' exceeds 4 MB limit.`);
        continue;
      }
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Read failed"));
        reader.readAsDataURL(file);
      });
      const base64 = dataUrl.includes(",") ? dataUrl.split(",")[1] : dataUrl;
      added.push({ filename: file.name, mime_type: file.type, base64_data: base64 });
    }
    setAttachments((prev) => [...prev, ...added].slice(0, 4));
    e.target.value = "";
  };

  const handleVoiceToggle = () => {
    const win = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
      webkitSpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
    };
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceNote("Voice input (Web Speech API) is not supported in this browser; type or paste text instead.");
      return;
    }
    setVoiceNote(null);
    const rec = new SpeechRec();
    rec.lang = "en-US";
    rec.interimResults = false;
    rec.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript || "";
      if (transcript) {
        setIdeaPrompt((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
      }
    };
    rec.onerror = () => {
      setListening(false);
      setVoiceNote("Voice capture unavailable or permission denied.");
    };
    rec.onend = () => setListening(false);
    setListening(true);
    rec.start();
  };

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (ideaPrompt.trim().length < 5 || analyzing) return;
    setAnalyzing(true);
    setErrorBanner(null);
    setStatusNotice(null);
    try {
      const overrides: Record<string, string> = {};
      for (const [k, v] of Object.entries(initialReqs)) {
        if (v.trim()) overrides[k] = v.trim();
      }
      const created = await api.analyzeGadgetConcept({
        title: ideaTitle.trim() || undefined,
        idea_prompt: ideaPrompt.trim(),
        project_id: activeProject?.id,
        reference_product: referenceProduct.trim() || undefined,
        requirements_overrides: overrides,
        attachments,
        project_file_ids: selectedFileIds,
      });
      setAnalyses((prev) => [created, ...prev]);
      setSelected(created);
      setStatusNotice(`Generated Universal Gadget Engineering blueprint (rev ${created.revision}).`);
      if (onProjectUpdated) await onProjectUpdated();
    } catch (err) {
      setErrorBanner(
        err instanceof ApiError
          ? `${err.message}${err.details?.hint ? ` (${String(err.details.hint)})` : ""}`
          : "Failed to analyze gadget concept."
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSaveRequirements = async (reanalyze: boolean) => {
    if (!selected) return;
    setSavingReqs(true);
    setErrorBanner(null);
    setStatusNotice(null);
    try {
      const updated = await api.updateGadgetRequirements(selected.id, {
        requirements_json: editedReqs,
        reanalyze,
      });
      setSelected(updated);
      setAnalyses((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      setStatusNotice(
        reanalyze
          ? `Reanalyzed concept with updated requirements (revision ${updated.revision}).`
          : "Saved requirement updates."
      );
      if (onProjectUpdated) await onProjectUpdated();
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to update requirements.");
    } finally {
      setSavingReqs(false);
    }
  };

  const handleCompareAlternatives = async () => {
    if (!selected || comparing) return;
    setComparing(true);
    setErrorBanner(null);
    try {
      const updated = await api.compareGadgetAlternatives(selected.id, {
        criteria: compareCriteria.trim() || "cost, power, complexity, manufacturability",
      });
      setSelected(updated);
      setAnalyses((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      setStatusNotice("Updated AI design alternatives comparison.");
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to compare alternatives.");
    } finally {
      setComparing(false);
    }
  };

  const handleRoadmapStatusChange = async (stageId: string, newStatus: RoadmapStageStatus) => {
    if (!selected) return;
    const updatedStages: RoadmapStageItem[] = selected.roadmap_json.map((st) =>
      st.id === stageId ? { ...st, status: newStatus } : st
    );
    setSavingRoadmap(true);
    setErrorBanner(null);
    try {
      const updated = await api.updateGadgetRoadmap(selected.id, updatedStages);
      setSelected(updated);
      setAnalyses((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      if (onProjectUpdated) await onProjectUpdated();
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to update roadmap.");
    } finally {
      setSavingRoadmap(false);
    }
  };

  const handleCreateProjectFromAnalysis = async () => {
    if (!selected || creatingProject) return;
    setCreatingProject(true);
    setErrorBanner(null);
    try {
      const proj = await api.createProjectFromAnalysis(selected.id, {
        name: selected.title,
        category: projectCategory,
        include_preliminary_components: true,
      });
      await loadAnalyses();
      await onProjectGenerated(proj);
      setStatusNotice(`Created engineering project "${proj.name}" from analysis.`);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to create project.");
    } finally {
      setCreatingProject(false);
    }
  };

  const handleSendFollowUp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !followUpInput.trim() || sendingFollowUp) return;
    const text = followUpInput.trim();
    setFollowUpInput("");
    setSendingFollowUp(true);
    setErrorBanner(null);
    try {
      const res = await api.followUpGadgetChat(selected.id, text);
      setFollowUpMessages((prev) => [...prev, res.user_message, res.assistant_message]);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Follow-up chat failed.");
    } finally {
      setSendingFollowUp(false);
    }
  };

  const handleCreateKbEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorBanner(null);
    try {
      await api.createEngineeringKnowledge({
        entry_type: newKbType,
        name: newKbName.trim(),
        domain: newKbDomain,
        summary: newKbSummary.trim(),
        source_reference: newKbSource.trim(),
        applicable_domains: [newKbDomain],
      });
      setShowAddKb(false);
      setNewKbName("");
      setNewKbSummary("");
      setNewKbSource("");
      await loadKnowledge();
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to add knowledge entry.");
    }
  };

  const missingQuestions = Array.isArray(selected?.requirements_json?.missing_information_questions)
    ? (selected?.requirements_json?.missing_information_questions as string[])
    : [];

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      {/* Top Engine Header */}
      <div className="panel-surface gold-accent-border flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-gold-500/30 bg-gold-500/10 text-gold-300">
            <Cpu className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-base font-bold text-white">Universal Gadget Engineering Engine</h1>
              <span className="rounded bg-obsidian-800 px-2 py-0.5 font-mono text-[10px] text-electric-300">
                {activeProject ? `Project: ${activeProject.name}` : "Any Invention Mode"}
              </span>
            </div>
            <p className="text-xs text-slate-400">
              Domain-agnostic idea understanding, domain detection, feasibility, 16-section architecture, and roadmap.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {selected && !selected.project_id && (
            <div className="flex items-center gap-1.5">
              <select
                value={projectCategory}
                onChange={(e) => setProjectCategory(e.target.value)}
                className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-xs text-slate-200"
              >
                {GADGET_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={creatingProject}
                onClick={handleCreateProjectFromAnalysis}
                className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-1.5 text-xs font-semibold text-obsidian-950 shadow-gold hover:brightness-110 disabled:opacity-50"
              >
                {creatingProject ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FolderPlus className="h-3.5 w-3.5" />}
                Save as Engineering Project
              </button>
            </div>
          )}

          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] ${
              aiStatus?.configured
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300"
            }`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${aiStatus?.configured ? "bg-emerald-400" : "bg-amber-400"}`} />
            {aiStatus?.configured ? `${aiStatus.active_provider} (${aiStatus.model || "default"})` : "Provider Not Configured"}
          </span>
        </div>
      </div>

      {!aiStatus?.configured && (
        <div className="panel-surface rounded-2xl border-amber-500/30 p-3.5 text-xs text-amber-100">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div>
              <span className="font-semibold">Live AI Provider Required for Concept Synthesis:</span>{" "}
              <span className="text-slate-300">{aiStatus?.setup_hint}</span>
            </div>
          </div>
        </div>
      )}

      {errorBanner && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          {errorBanner}
        </div>
      )}
      {statusNotice && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {statusNotice}
        </div>
      )}

      {/* Workspace Tabs & Analysis Selector */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ["idea", "Idea & Domains", Sparkles],
              ["requirements", "Requirements", Save],
              ["breakdown", "Feasibility & Breakdown", Layers],
              ["roadmap", "Alternatives & Roadmap", GitCompare],
              ["followup", "Follow-Up Chat", MessageSquare],
              ["knowledge", "Knowledge Base", BookOpen],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                activeTab === id
                  ? "border-electric-500/40 bg-electric-500/15 text-electric-300"
                  : "border-slate-800 bg-obsidian-900/90 text-slate-300 hover:border-slate-700"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        {analyses.length > 0 && activeTab !== "knowledge" && (
          <select
            value={selected?.id || ""}
            onChange={(e) => setSelected(analyses.find((a) => a.id === e.target.value) || null)}
            className="max-w-xs rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
          >
            {analyses.map((a) => (
              <option key={a.id} value={a.id}>
                {a.title} (rev {a.revision})
              </option>
            ))}
          </select>
        )}
      </div>

      {/* TAB 1: IDEA INPUT & DOMAIN DETECTION */}
      {activeTab === "idea" && (
        <div className="grid gap-4 lg:grid-cols-12">
          <form onSubmit={handleAnalyze} className="panel-surface space-y-3 rounded-2xl p-4 lg:col-span-6">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Universal Idea Input</h2>
              <button
                type="button"
                onClick={handleVoiceToggle}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] ${
                  listening
                    ? "border-rose-500/40 bg-rose-500/15 text-rose-300"
                    : "border-slate-800 bg-obsidian-950 text-slate-300 hover:text-white"
                }`}
              >
                {listening ? <MicOff className="h-3 w-3" /> : <Mic className="h-3 w-3" />}
                {listening ? "Listening..." : "Voice Input"}
              </button>
            </div>
            {voiceNote && <p className="text-[11px] text-amber-300">{voiceNote}</p>}

            <input
              type="text"
              value={ideaTitle}
              onChange={(e) => setIdeaTitle(e.target.value)}
              placeholder="Optional gadget name (e.g., Autonomous Orchard Drone)"
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
            />

            <textarea
              rows={5}
              required
              value={ideaPrompt}
              onChange={(e) => setIdeaPrompt(e.target.value)}
              placeholder="Describe any gadget, hardware device, or novel experimental invention—what it does, who uses it, environment, and constraints..."
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
            />

            <input
              type="text"
              value={referenceProduct}
              onChange={(e) => setReferenceProduct(e.target.value)}
              placeholder="Existing product references / benchmarks (optional, e.g., Similar to Oura Ring Gen 4 + LoRa beacon)"
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
            />

            {/* Concept Sketches & Reference Images */}
            <div className="space-y-2 rounded-xl border border-slate-800/80 bg-obsidian-950/70 p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-300">Sketches & Concept Images</span>
                <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-electric-500/35 bg-electric-500/10 px-2.5 py-1 text-[11px] font-medium text-electric-300 hover:bg-electric-500/20">
                  <ImagePlus className="h-3.5 w-3.5" />
                  Attach Image
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    multiple
                    onChange={handleImageUpload}
                    className="hidden"
                  />
                </label>
              </div>
              {attachments.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {attachments.map((att, idx) => (
                    <div
                      key={`${att.filename}-${idx}`}
                      className="flex items-center gap-2 rounded-lg border border-slate-800 bg-obsidian-900 px-2 py-1 text-[11px] text-slate-300"
                    >
                      <span className="max-w-[140px] truncate">{att.filename}</span>
                      <button
                        type="button"
                        onClick={() => setAttachments((p) => p.filter((_, i) => i !== idx))}
                        className="text-slate-400 hover:text-rose-400"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              {activeProject && projectFiles.length > 0 && (
                <div className="pt-1">
                  <span className="text-[10px] uppercase tracking-wider text-slate-500">
                    Attach Project Vault Artifacts
                  </span>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {projectFiles.slice(0, 6).map((f) => {
                      const checked = selectedFileIds.includes(f.id);
                      return (
                        <button
                          key={f.id}
                          type="button"
                          onClick={() =>
                            setSelectedFileIds((prev) =>
                              checked ? prev.filter((id) => id !== f.id) : [...prev, f.id]
                            )
                          }
                          className={`rounded-md border px-2 py-0.5 text-[10px] ${
                            checked
                              ? "border-gold-500/50 bg-gold-500/15 text-gold-300"
                              : "border-slate-800 bg-obsidian-900 text-slate-400"
                          }`}
                        >
                          {f.original_filename}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => setShowInitialReqs((s) => !s)}
              className="text-[11px] font-medium text-electric-300 hover:underline"
            >
              {showInitialReqs ? "Hide optional constraint overrides" : "+ Specify optional constraints (budget, power, size, safety...)"}
            </button>

            {showInitialReqs && (
              <div className="grid gap-2 sm:grid-cols-2">
                {REQUIREMENT_FIELDS.slice(2, 10).map(([key, label, ph]) => (
                  <input
                    key={key}
                    type="text"
                    value={initialReqs[key] || ""}
                    onChange={(e) => setInitialReqs((p) => ({ ...p, [key]: e.target.value }))}
                    placeholder={`${label}: ${ph}`}
                    className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-[11px] text-slate-200 placeholder-slate-500"
                  />
                ))}
              </div>
            )}

            <button
              type="submit"
              disabled={analyzing || ideaPrompt.trim().length < 5}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-electric-500 px-4 py-2.5 text-xs font-semibold text-obsidian-950 hover:bg-electric-400 disabled:opacity-50"
            >
              {analyzing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              {analyzing ? "Running Universal Gadget Engine..." : "Analyze Concept & Detect Domains"}
            </button>
          </form>

          {/* Detected Domains & Idea Understanding Summary */}
          <div className="panel-surface space-y-4 rounded-2xl p-4 lg:col-span-6">
            {loadingAnalyses ? (
              <div className="flex items-center justify-center py-12 text-xs text-slate-400">
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Loading analyses...
              </div>
            ) : !selected ? (
              <div className="flex flex-col items-center justify-center py-14 text-center">
                <Compass className="h-8 w-8 text-slate-600" />
                <p className="mt-2 text-sm font-medium text-slate-200">No gadget analysis selected</p>
                <p className="mt-1 max-w-sm text-xs text-slate-500">
                  Submit any invention idea on the left to detect required engineering domains, extract
                  requirements, assess feasibility, and build a development roadmap.
                </p>
              </div>
            ) : (
              <>
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-white">{selected.title}</h3>
                    <span className="rounded bg-obsidian-800 px-2 py-0.5 font-mono text-[10px] text-gold-300">
                      Rev {selected.revision}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {String(selected.requirements_json?.purpose || selected.idea_prompt)}
                  </p>
                </div>

                <div className="space-y-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-electric-300">
                    Detected Engineering Domains ({selected.domains_json.length})
                  </h4>
                  <div className="space-y-2">
                    {selected.domains_json.map((dom) => (
                      <div
                        key={dom.domain}
                        className="rounded-xl border border-slate-800 bg-obsidian-950/80 p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-white">{formatDomainLabel(dom.domain)}</span>
                          <span
                            className={`rounded px-1.5 py-0.5 font-mono text-[10px] uppercase ${
                              dom.relevance === "primary"
                                ? "bg-gold-500/15 text-gold-300"
                                : "bg-slate-800 text-slate-300"
                            }`}
                          >
                            {dom.relevance}
                          </span>
                        </div>
                        {dom.rationale && <p className="mt-1 text-[11px] text-slate-400">{dom.rationale}</p>}
                      </div>
                    ))}
                  </div>
                </div>

                {missingQuestions.length > 0 && (
                  <div className="space-y-2 rounded-xl border border-amber-500/30 bg-amber-500/5 p-3">
                    <h4 className="text-xs font-semibold text-amber-300">
                      Missing Information Questions ({missingQuestions.length})
                    </h4>
                    <ul className="list-disc space-y-1 pl-4 text-[11px] text-slate-300">
                      {missingQuestions.map((q, idx) => (
                        <li key={idx}>{q}</li>
                      ))}
                    </ul>
                    <button
                      type="button"
                      onClick={() => {
                        setFollowUpInput(missingQuestions.map((q, i) => `${i + 1}. ${q} `).join("\n"));
                        setActiveTab("followup");
                      }}
                      className="mt-1 text-[11px] font-medium text-electric-300 hover:underline"
                    >
                      Answer in Follow-Up Chat →
                    </button>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: REQUIREMENTS EDITOR */}
      {activeTab === "requirements" && (
        <div className="panel-surface space-y-4 rounded-2xl p-5">
          {!selected ? (
            <p className="text-xs text-slate-400">Run or select a gadget analysis first to edit its requirements.</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-bold text-white">Idea Understanding & Requirements Editor</h2>
                  <p className="text-xs text-slate-400">
                    Fill unstated constraints without inventing assumptions, then save or reanalyze the architecture.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={savingReqs}
                    onClick={() => handleSaveRequirements(false)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-obsidian-800 disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save Changes
                  </button>
                  <button
                    type="button"
                    disabled={savingReqs}
                    onClick={() => handleSaveRequirements(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-3 py-1.5 text-xs font-semibold text-obsidian-950 hover:bg-electric-400 disabled:opacity-50"
                  >
                    {savingReqs ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                    Save & Reanalyze Project
                  </button>
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-2">
                {REQUIREMENT_FIELDS.map(([key, label, ph]) => (
                  <div key={key} className="space-y-1">
                    <label className="block text-[11px] font-medium text-slate-300">{label}</label>
                    <input
                      type="text"
                      value={String(editedReqs[key] ?? "")}
                      onChange={(e) => setEditedReqs((p) => ({ ...p, [key]: e.target.value }))}
                      placeholder={ph}
                      className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 placeholder-slate-600 focus:border-electric-500 focus:outline-none"
                    />
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 3: FEASIBILITY & 16-SECTION BREAKDOWN */}
      {activeTab === "breakdown" && (
        <div className="space-y-4">
          {!selected ? (
            <div className="panel-surface rounded-2xl p-5 text-xs text-slate-400">
              Run or select a gadget analysis to view the feasibility report and tailored engineering breakdown.
            </div>
          ) : (
            <>
              <div className="panel-surface space-y-3 rounded-2xl p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-bold text-white">Feasibility Analysis</h2>
                  <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 font-mono text-[10px] text-amber-300">
                    <ShieldAlert className="h-3 w-3" />
                    Preliminary AI Estimate — Not Physically Verified
                  </span>
                </div>
                <p className="text-[11px] text-slate-400">
                  {String(selected.feasibility_json?.verified_vs_estimated_note || "")}
                </p>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {Object.entries(selected.feasibility_json || {})
                    .filter(([k]) => !["verification_status", "verified_vs_estimated_note"].includes(k))
                    .map(([key, val]) => (
                      <div key={key} className="rounded-xl border border-slate-800 bg-obsidian-950/80 p-3 text-xs">
                        <div className="font-semibold text-gold-300">{formatDomainLabel(key)}</div>
                        <div className="mt-1 text-[11px] text-slate-300">
                          <MarkdownRenderer content={renderBreakdownValue(val)} />
                        </div>
                      </div>
                    ))}
                </div>
              </div>

              <div className="panel-surface space-y-3 rounded-2xl p-5">
                <h2 className="text-sm font-bold text-white">
                  Complete Engineering Breakdown (Relevant Sections)
                </h2>
                <div className="grid gap-3 md:grid-cols-2">
                  {BREAKDOWN_ORDER.map(([key, title]) => {
                    const val = selected.breakdown_json?.[key];
                    if (!val) return null;
                    return (
                      <div key={key} className="rounded-xl border border-slate-800 bg-obsidian-950/85 p-3.5 text-xs">
                        <h3 className="mb-1.5 font-semibold text-electric-300">{title}</h3>
                        <MarkdownRenderer content={renderBreakdownValue(val)} />
                      </div>
                    );
                  })}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 4: DESIGN ALTERNATIVES & ROADMAP */}
      {activeTab === "roadmap" && (
        <div className="space-y-4">
          {!selected ? (
            <div className="panel-surface rounded-2xl p-5 text-xs text-slate-400">
              Run or select a gadget analysis to compare design alternatives and track the roadmap.
            </div>
          ) : (
            <>
              <div className="panel-surface space-y-3 rounded-2xl p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-bold text-white">Design Alternatives Comparison</h2>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={compareCriteria}
                      onChange={(e) => setCompareCriteria(e.target.value)}
                      placeholder="Comparison criteria..."
                      className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1 text-xs text-slate-200"
                    />
                    <button
                      type="button"
                      disabled={comparing}
                      onClick={handleCompareAlternatives}
                      className="inline-flex items-center gap-1 rounded-lg border border-electric-500/40 bg-electric-500/15 px-3 py-1 text-xs font-semibold text-electric-300 hover:bg-electric-500/25 disabled:opacity-50"
                    >
                      {comparing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <GitCompare className="h-3.5 w-3.5" />}
                      Compare Alternatives
                    </button>
                  </div>
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  {(selected.alternatives_json || []).map((alt, idx) => (
                    <div key={idx} className="rounded-xl border border-slate-800 bg-obsidian-950/90 p-3.5 text-xs space-y-1.5">
                      <div className="font-semibold text-gold-300">{String(alt.name || `Option ${idx + 1}`)}</div>
                      <p className="text-[11px] text-slate-300">{String(alt.summary || "")}</p>
                      {Array.isArray(alt.pros) && (
                        <div className="text-[11px] text-emerald-300">
                          <strong>Pros:</strong> {alt.pros.join("; ")}
                        </div>
                      )}
                      {Array.isArray(alt.cons) && (
                        <div className="text-[11px] text-rose-300">
                          <strong>Cons:</strong> {alt.cons.join("; ")}
                        </div>
                      )}
                      {Boolean(alt.best_when) && (
                        <div className="text-[10px] text-slate-400">Best when: {String(alt.best_when)}</div>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <div className="panel-surface space-y-3 rounded-2xl p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold text-white">Development Roadmap & Progress</h2>
                  {savingRoadmap && <Loader2 className="h-4 w-4 animate-spin text-electric-400" />}
                </div>
                <div className="space-y-2.5">
                  {(selected.roadmap_json || []).map((stage) => (
                    <div
                      key={stage.id}
                      className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-slate-800 bg-obsidian-950/90 p-3.5 text-xs"
                    >
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center gap-2">
                          <CheckCircle2
                            className={`h-4 w-4 ${
                              stage.status === "completed" ? "text-emerald-400" : "text-slate-600"
                            }`}
                          />
                          <span className="font-mono text-[10px] uppercase text-gold-300">{stage.stage}</span>
                          <span className="font-semibold text-white">{stage.title}</span>
                        </div>
                        {stage.deliverables.length > 0 && (
                          <ul className="list-disc pl-6 text-[11px] text-slate-300">
                            {stage.deliverables.map((d, i) => (
                              <li key={i}>{d}</li>
                            ))}
                          </ul>
                        )}
                        {stage.verification_gate && (
                          <p className="pl-6 text-[10px] text-electric-300">
                            Verification Gate: {stage.verification_gate}
                          </p>
                        )}
                      </div>

                      <select
                        value={stage.status}
                        disabled={savingRoadmap}
                        onChange={(e) => handleRoadmapStatusChange(stage.id, e.target.value as RoadmapStageStatus)}
                        className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1 text-xs text-slate-200"
                      >
                        <option value="pending">Pending</option>
                        <option value="in_progress">In Progress</option>
                        <option value="completed">Completed</option>
                        <option value="blocked">Blocked</option>
                      </select>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 5: FOLLOW-UP CHAT */}
      {activeTab === "followup" && (
        <div className="panel-surface flex flex-col space-y-3 rounded-2xl p-4">
          {!selected ? (
            <p className="text-xs text-slate-400">Run or select a gadget analysis first to start a follow-up conversation.</p>
          ) : (
            <>
              <div className="max-h-[420px] space-y-3 overflow-y-auto pr-1">
                {followUpMessages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`rounded-xl border p-3 text-xs ${
                      msg.role === "user"
                        ? "ml-8 border-electric-500/30 bg-electric-500/10 text-slate-100"
                        : "mr-4 border-slate-800 bg-obsidian-950/90"
                    }`}
                  >
                    <div className="mb-1 font-mono text-[10px] text-gold-300">
                      {msg.role === "user" ? "ENGINEER" : "GADGET ENGINE + AI BRAIN"}
                    </div>
                    <MarkdownRenderer content={msg.content} />
                  </div>
                ))}
              </div>
              <form onSubmit={handleSendFollowUp} className="flex gap-2 border-t border-slate-800 pt-3">
                <input
                  type="text"
                  value={followUpInput}
                  onChange={(e) => setFollowUpInput(e.target.value)}
                  placeholder="Clarify missing requirements or ask a follow-up architecture question..."
                  className="flex-1 rounded-xl border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 focus:border-electric-500 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={sendingFollowUp || !followUpInput.trim()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-electric-400 disabled:opacity-50"
                >
                  {sendingFollowUp ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
                  Ask
                </button>
              </form>
            </>
          )}
        </div>
      )}

      {/* TAB 6: SEARCHABLE ENGINEERING KNOWLEDGE BASE */}
      {activeTab === "knowledge" && (
        <div className="panel-surface space-y-4 rounded-2xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold text-white">Engineering Knowledge Base</h2>
              <p className="text-xs text-slate-400">
                Curated, source-attributed technologies, component categories, protocols, materials, manufacturing methods & standards.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowAddKb((s) => !s)}
              className="inline-flex items-center gap-1 rounded-xl bg-gold-500 px-3 py-1.5 text-xs font-semibold text-obsidian-950 hover:bg-gold-400"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Verified Entry
            </button>
          </div>

          {showAddKb && (
            <form onSubmit={handleCreateKbEntry} className="grid gap-2.5 rounded-xl border border-gold-500/30 bg-obsidian-950 p-3.5 text-xs sm:grid-cols-2">
              <input
                required
                value={newKbName}
                onChange={(e) => setNewKbName(e.target.value)}
                placeholder="Entry name (e.g., LoRaWAN Regional Parameters RP2)"
                className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-slate-100"
              />
              <input
                required
                value={newKbSource}
                onChange={(e) => setNewKbSource(e.target.value)}
                placeholder="Verified source reference (standard, spec, datasheet)"
                className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-slate-100"
              />
              <select
                value={newKbType}
                onChange={(e) => setNewKbType(e.target.value)}
                className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-slate-100"
              >
                {kbTypes.map((t) => (
                  <option key={t} value={t}>
                    {formatDomainLabel(t)}
                  </option>
                ))}
              </select>
              <select
                value={newKbDomain}
                onChange={(e) => setNewKbDomain(e.target.value)}
                className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-slate-100"
              >
                {kbDomains.map((d) => (
                  <option key={d} value={d}>
                    {formatDomainLabel(d)}
                  </option>
                ))}
              </select>
              <textarea
                required
                rows={2}
                value={newKbSummary}
                onChange={(e) => setNewKbSummary(e.target.value)}
                placeholder="Technical summary..."
                className="rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-slate-100 sm:col-span-2"
              />
              <div className="flex justify-end gap-2 sm:col-span-2">
                <button type="button" onClick={() => setShowAddKb(false)} className="px-3 py-1 text-slate-400">
                  Cancel
                </button>
                <button type="submit" className="rounded-lg bg-gold-500 px-3 py-1 font-semibold text-obsidian-950">
                  Save Entry
                </button>
              </div>
            </form>
          )}

          <div className="flex flex-wrap gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={kbSearch}
                onChange={(e) => setKbSearch(e.target.value)}
                placeholder="Search protocols, standards, materials, components..."
                className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-1.5 pl-8 pr-3 text-xs text-slate-100"
              />
            </div>
            <select
              value={kbTypeFilter}
              onChange={(e) => setKbTypeFilter(e.target.value)}
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              <option value="">All Categories</option>
              {kbTypes.map((t) => (
                <option key={t} value={t}>
                  {formatDomainLabel(t)}
                </option>
              ))}
            </select>
            <select
              value={kbDomainFilter}
              onChange={(e) => setKbDomainFilter(e.target.value)}
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              <option value="">All Domains</option>
              {kbDomains.map((d) => (
                <option key={d} value={d}>
                  {formatDomainLabel(d)}
                </option>
              ))}
            </select>
          </div>

          {loadingKb ? (
            <div className="py-8 text-center text-xs text-slate-400">Loading engineering knowledge...</div>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {kbEntries.map((entry) => (
                <div key={entry.id} className="rounded-xl border border-slate-800 bg-obsidian-950/90 p-3.5 text-xs space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[10px] uppercase text-gold-300">
                      {entry.entry_type} · {formatDomainLabel(entry.domain)}
                    </span>
                    <span className="font-mono text-[10px] text-slate-500">
                      {entry.is_curated ? "Curated" : "User Verified"}
                    </span>
                  </div>
                  <h3 className="font-semibold text-white">{entry.name}</h3>
                  <p className="text-[11px] leading-relaxed text-slate-300">{entry.summary}</p>
                  <div className="text-[10px] text-electric-300">Source: {entry.source_reference}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
