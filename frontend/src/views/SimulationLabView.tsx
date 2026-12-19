import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  Box,
  CheckCircle2,
  Cpu,
  Download,
  Flame,
  FolderPlus,
  GitCompare,
  History,
  Info,
  Loader2,
  Play,
  ShieldAlert,
  Square,
  Trash2,
  Wind,
  Zap,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import type {
  AIProviderStatus,
  CadDesign,
  CircuitDesign,
  ProjectDetail,
  SimulationCapabilities,
  SimulationCompareResult,
  SimulationDomain,
  SimulationRun,
} from "../types";

interface SimulationLabViewProps {
  activeProject: ProjectDetail | null;
  aiStatus: AIProviderStatus | null;
  onUpdated?: () => Promise<void> | void;
}

const DOMAIN_META: Record<
  SimulationDomain,
  { label: string; icon: React.ComponentType<{ className?: string }>; accent: string }
> = {
  electronics: { label: "Electronics", icon: Zap, accent: "text-electric-300" },
  mechanical: { label: "Mechanical FEA", icon: Box, accent: "text-gold-300" },
  thermal: { label: "Thermal", icon: Flame, accent: "text-amber-300" },
  robotics: { label: "Robotics", icon: Bot, accent: "text-emerald-300" },
  motion_physics: { label: "Motion & Physics", icon: Activity, accent: "text-sky-300" },
  environmental: { label: "Environmental", icon: Wind, accent: "text-purple-300" },
};

const EXTERNAL_ENGINES_BY_DOMAIN: Record<SimulationDomain, Array<{ id: string; label: string }>> = {
  electronics: [
    { id: "auto", label: "Auto / Built-in SciPy ODE Solver" },
    { id: "ngspice", label: "External: ngspice CLI" },
    { id: "wokwi", label: "External: Wokwi CLI" },
  ],
  mechanical: [
    { id: "auto", label: "Auto / Built-in Euler-Bernoulli FEA" },
    { id: "freecad_fem", label: "External: FreeCAD FEM" },
    { id: "calculix", label: "External: CalculiX (ccx)" },
  ],
  thermal: [{ id: "auto", label: "Auto / Built-in SciPy 2-Node RC Thermal" }],
  robotics: [
    { id: "auto", label: "Auto / Built-in Planar Kinematics + URDF/SDF" },
    { id: "gazebo", label: "External: Gazebo (gz)" },
    { id: "ros2", label: "External: ROS 2 CLI" },
  ],
  motion_physics: [{ id: "auto", label: "Auto / Built-in SciPy Rigid-Body Solver" }],
  environmental: [{ id: "auto", label: "Analytical Estimator (Estimate Only)" }],
};

const SeriesChart: React.FC<{ series: Array<Record<string, unknown>> }> = ({ series }) => {
  if (!series.length) {
    return (
      <div className="flex h-44 items-center justify-center rounded-xl border border-slate-800 bg-obsidian-950/70 text-xs text-slate-500">
        No numerical curve points emitted for this subtype (see metrics table).
      </div>
    );
  }
  const sample = series[0];
  const numericKeys = Object.keys(sample).filter((k) => typeof sample[k] === "number");
  if (numericKeys.length < 2) {
    return (
      <div className="flex h-44 items-center justify-center rounded-xl border border-slate-800 bg-obsidian-950/70 text-xs text-slate-500">
        {series.length} discrete records captured (view report metrics).
      </div>
    );
  }

  const xKey = numericKeys[0];
  const y1Key = numericKeys[1];
  const y2Key = numericKeys.length > 2 ? numericKeys[2] : null;

  const xs = series.map((p) => Number(p[xKey] ?? 0));
  const y1s = series.map((p) => Number(p[y1Key] ?? 0));
  const y2s = y2Key ? series.map((p) => Number(p[y2Key] ?? 0)) : [];

  const minX = Math.min(...xs);
  const maxX = Math.max(...xs) === minX ? minX + 1 : Math.max(...xs);
  const minY1 = Math.min(...y1s);
  const maxY1 = Math.max(...y1s) === minY1 ? minY1 + 1 : Math.max(...y1s);
  const minY2 = y2s.length ? Math.min(...y2s) : 0;
  const maxY2 = y2s.length ? (Math.max(...y2s) === minY2 ? minY2 + 1 : Math.max(...y2s)) : 1;

  const W = 540;
  const H = 170;
  const pad = 16;

  const pts1 = series
    .map((_p, i) => {
      const px = pad + ((xs[i] - minX) / (maxX - minX)) * (W - 2 * pad);
      const py = H - pad - ((y1s[i] - minY1) / (maxY1 - minY1)) * (H - 2 * pad);
      return `${px.toFixed(1)},${py.toFixed(1)}`;
    })
    .join(" ");

  const pts2 = y2Key
    ? series
        .map((_p, i) => {
          const px = pad + ((xs[i] - minX) / (maxX - minX)) * (W - 2 * pad);
          const py = H - pad - ((y2s[i] - minY2) / (maxY2 - minY2)) * (H - 2 * pad);
          return `${px.toFixed(1)},${py.toFixed(1)}`;
        })
        .join(" ")
    : "";

  return (
    <div className="rounded-xl border border-slate-800 bg-obsidian-950/80 p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
        <span className="text-slate-400">
          X: {xKey} [{minX.toFixed(2)} .. {maxX.toFixed(2)}]
        </span>
        <div className="flex items-center gap-3">
          <span className="text-electric-300">
            ● {y1Key} ({minY1.toFixed(2)} .. {maxY1.toFixed(2)})
          </span>
          {y2Key && (
            <span className="text-gold-300">
              ● {y2Key} ({minY2.toFixed(2)} .. {maxY2.toFixed(2)})
            </span>
          )}
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-44 w-full">
        <line x1={pad} y1={H - pad} x2={W - pad} y2={H - pad} stroke="#334155" strokeWidth="1" />
        <line x1={pad} y1={pad} x2={pad} y2={H - pad} stroke="#334155" strokeWidth="1" />
        <polyline fill="none" stroke="#38bdf8" strokeWidth="2.2" points={pts1} />
        {pts2 && <polyline fill="none" stroke="#f59e0b" strokeWidth="1.8" strokeDasharray="4 2" points={pts2} />}
      </svg>
    </div>
  );
};

export const SimulationLabView: React.FC<SimulationLabViewProps> = ({
  activeProject,
  aiStatus,
  onUpdated,
}) => {
  const [capabilities, setCapabilities] = useState<SimulationCapabilities | null>(null);
  const [runs, setRuns] = useState<SimulationRun[]>([]);
  const [cadDesigns, setCadDesigns] = useState<CadDesign[]>([]);
  const [circuits, setCircuits] = useState<CircuitDesign[]>([]);

  const [domain, setDomain] = useState<SimulationDomain>("electronics");
  const [simType, setSimType] = useState<string>("rc_transient");
  const [engine, setEngine] = useState<string>("auto");
  const [runName, setRunName] = useState<string>("RC Step Validation");
  const [inputs, setInputs] = useState<Record<string, unknown>>({
    v_in: 5.0,
    r_ohm: 1000.0,
    c_uf: 10.0,
    duration_ms: 50.0,
  });
  const [partsJsonText, setPartsJsonText] = useState<string>("");
  const [selectedCadId, setSelectedCadId] = useState<string>("");
  const [selectedCircuitId, setSelectedCircuitId] = useState<string>("");

  const [selectedRun, setSelectedRun] = useState<SimulationRun | null>(null);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const abortRef = useRef<AbortController | null>(null);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [showMatrix, setShowMatrix] = useState(false);

  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareResult, setCompareResult] = useState<SimulationCompareResult | null>(null);

  const [aiGoal, setAiGoal] = useState("");
  const [aiOutput, setAiOutput] = useState<string | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  const refreshData = useCallback(async () => {
    try {
      const [caps, runList, cadRes, cirRes] = await Promise.all([
        api.getSimulationCapabilities(),
        api.listSimulationRuns(activeProject ? { project_id: activeProject.id } : undefined),
        api.listCadDesigns(activeProject?.id),
        api.listCircuits(activeProject?.id),
      ]);
      setCapabilities(caps);
      setRuns(runList.items);
      setCadDesigns(cadRes.items);
      setCircuits(cirRes.items);
      if (runList.items.length > 0 && !selectedRun) {
        setSelectedRun(runList.items[0]);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to initialize Simulation Lab.");
    }
  }, [activeProject, selectedRun]);

  useEffect(() => {
    refreshData();
  }, [activeProject?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const currentDomainCfg = capabilities?.domains?.[domain];
  const subtypes = useMemo(() => currentDomainCfg?.subtypes || [], [currentDomainCfg]);

  const handleSelectDomain = (nextDomain: SimulationDomain) => {
    setDomain(nextDomain);
    setEngine("auto");
    setErrorMsg(null);
    const first = capabilities?.domains?.[nextDomain]?.subtypes?.[0];
    if (first) {
      setSimType(first.id);
      setRunName(`${DOMAIN_META[nextDomain].label}: ${first.label.split(" ")[0]}`);
      const defaults = { ...first.default_inputs };
      setInputs(defaults);
      setPartsJsonText(defaults.parts ? JSON.stringify(defaults.parts, null, 2) : "");
    }
  };

  const handleSelectSubtype = (nextType: string) => {
    setSimType(nextType);
    const match = subtypes.find((s) => s.id === nextType);
    if (match) {
      setRunName(match.label);
      const defaults = { ...match.default_inputs };
      setInputs(defaults);
      setPartsJsonText(defaults.parts ? JSON.stringify(defaults.parts, null, 2) : "");
    }
  };

  const handleRunSimulation = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    setRunning(true);
    setProgress(25);

    const payloadInputs = { ...inputs };
    if (partsJsonText.trim()) {
      try {
        payloadInputs.parts = JSON.parse(partsJsonText);
      } catch {
        setRunning(false);
        setProgress(0);
        setErrorMsg("Parts JSON array is malformed.");
        return;
      }
    }

    const controller = new AbortController();
    abortRef.current = controller;
    try {
      setProgress(60);
      const res = await api.createAndRunSimulation(
        {
          name: runName.trim() || `${domain} ${simType}`,
          domain,
          simulation_type: simType,
          requested_engine: engine,
          project_id: activeProject?.id || null,
          cad_design_id: selectedCadId || null,
          circuit_design_id: selectedCircuitId || null,
          inputs_json: payloadInputs,
        },
        controller.signal
      );
      setProgress(100);
      setSelectedRun(res);
      setRuns((prev) => [res, ...prev.filter((r) => r.id !== res.id)]);
      setStatusMsg(`Simulation completed with ${res.actual_solver} (${res.duration_ms ?? 0} ms).`);
      await onUpdated?.();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setErrorMsg("Simulation request stopped by user before completion.");
      } else if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Simulation execution failed.");
      }
      // Refresh run history so failed/unavailable attempts logged on backend appear
      const list = await api.listSimulationRuns(activeProject ? { project_id: activeProject.id } : undefined);
      setRuns(list.items);
      if (list.items[0]) setSelectedRun(list.items[0]);
    } finally {
      setRunning(false);
      abortRef.current = null;
    }
  };

  const handleStopSimulation = async () => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    if (selectedRun && (selectedRun.status === "running" || selectedRun.status === "queued")) {
      const updated = await api.cancelSimulationRun(selectedRun.id);
      setSelectedRun(updated);
      setRuns((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    }
    setRunning(false);
    setProgress(0);
  };

  const handleCompare = async () => {
    if (compareIds.length < 2) return;
    setErrorMsg(null);
    try {
      const res = await api.compareSimulationRuns({ run_ids: compareIds, include_ai_summary: false });
      setCompareResult(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Comparison failed.");
    }
  };

  const handleAiRecommend = async () => {
    if (!aiGoal.trim()) return;
    setAiLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.aiRecommendSimulation({
        project_id: activeProject?.id,
        goal: aiGoal.trim(),
        proposed_domain: domain,
        proposed_simulation_type: simType,
        proposed_inputs: inputs,
      });
      setAiOutput(res.recommendation);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "AI Simulation Assistant unavailable.");
    } finally {
      setAiLoading(false);
    }
  };

  const handleAiExplain = async () => {
    if (!selectedRun) return;
    setAiLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.aiExplainSimulation({ run_id: selectedRun.id });
      setAiOutput(res.explanation);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "AI Simulation Assistant unavailable.");
    } finally {
      setAiLoading(false);
    }
  };

  const handleExport = async (fmt: string, saveToVault: boolean) => {
    if (!selectedRun) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      if (saveToVault) {
        const pf = await api.saveSimulationArtifactToProject(selectedRun.id, fmt);
        setStatusMsg(`Saved '${pf.original_filename}' to project vault.`);
        await onUpdated?.();
      } else {
        await api.downloadSimulationArtifact(selectedRun.id, fmt);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Export failed.");
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {/* Header & Tool Capability Strip */}
      <section className="panel-surface gold-accent-border rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-mono text-gold-300">
              <Activity className="h-4 w-4" />
              STEP 6 · ADVANCED ENGINEERING SIMULATION LAB
            </div>
            <h1 className="mt-1 text-xl font-bold text-white">
              Multi-Domain Engineering Simulation & Validation Workspace
            </h1>
            <p className="mt-1 text-xs text-slate-400">
              Built-in SciPy/NumPy ODE, Beam FEA, Thermal RC & Planar Physics solvers paired with honest external tool probes & netlist/URDF/FEM exports.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-[11px] text-emerald-300">
              SciPy {capabilities?.built_in_runtime?.scipy || "Ready"} · Built-in Solvers Active
            </span>
            <button
              type="button"
              onClick={() => setShowMatrix((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-xs text-slate-200 hover:border-electric-400"
            >
              <Info className="h-3.5 w-3.5 text-electric-300" />
              {showMatrix ? "Hide Implementation Matrix" : "Solver & Tool Status"}
            </button>
          </div>
        </div>

        {/* External Tool Probe Badges */}
        {capabilities && (
          <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-800/80 pt-3">
            {Object.entries(capabilities.external_tools).map(([toolName, info]) => (
              <span
                key={toolName}
                className={`rounded-md border px-2 py-0.5 font-mono text-[11px] ${
                  info.installed
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                    : "border-slate-700 bg-obsidian-950 text-slate-400"
                }`}
              >
                {toolName}: {info.installed ? "INSTALLED" : "NOT INSTALLED (Artifact Export Only)"}
              </span>
            ))}
          </div>
        )}

        {showMatrix && capabilities && (
          <div className="mt-4 overflow-x-auto rounded-xl border border-slate-800 bg-obsidian-950/90 p-3">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-1.5 pr-3">Domain</th>
                  <th className="py-1.5 pr-3">Genuinely Implemented</th>
                  <th className="py-1.5 pr-3">External Integration</th>
                  <th className="py-1.5">Honesty Scope</th>
                </tr>
              </thead>
              <tbody>
                {capabilities.implementation_matrix.map((row) => (
                  <tr key={row.domain} className="border-b border-slate-800/50 text-slate-300">
                    <td className="py-2 pr-3 font-semibold text-gold-300">{row.domain}</td>
                    <td className="py-2 pr-3">{row.genuinely_implemented}</td>
                    <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{row.externally_integrated}</td>
                    <td className="py-2 text-slate-400">{row.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Alerts */}
      {errorMsg && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <span>{errorMsg}</span>
        </div>
      )}
      {statusMsg && (
        <div className="flex items-start gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Domain Tabs */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {(Object.keys(DOMAIN_META) as SimulationDomain[]).map((domKey) => {
          const meta = DOMAIN_META[domKey];
          const Icon = meta.icon;
          const active = domain === domKey;
          return (
            <button
              key={domKey}
              type="button"
              onClick={() => handleSelectDomain(domKey)}
              className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-left text-xs font-semibold transition ${
                active
                  ? "border-gold-400/70 bg-gold-500/15 text-white"
                  : "border-slate-800 bg-obsidian-900/80 text-slate-300 hover:border-slate-700"
              }`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${meta.accent}`} />
              <span className="truncate">{meta.label}</span>
            </button>
          );
        })}
      </div>

      {/* Main Split: Configuration Panel + Results & Reports */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left: Configuration & Controls */}
        <form onSubmit={handleRunSimulation} className="panel-surface space-y-4 rounded-2xl p-4 lg:col-span-5">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2.5">
            <h2 className="text-sm font-semibold text-white">Simulation Configuration</h2>
            <span className="font-mono text-[11px] text-slate-400">
              {activeProject ? `Project: ${activeProject.name}` : "Standalone Run"}
            </span>
          </div>

          {domain === "environmental" && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
              <ShieldAlert className="mr-1 inline h-3.5 w-3.5" />
              Analytical estimates only — outputs do NOT certify IP ratings, MIL-STD compliance, or physical durability.
            </div>
          )}

          <div className="space-y-3 text-xs">
            <div>
              <label className="mb-1 block text-slate-400">Simulation Name</label>
              <input
                value={runName}
                onChange={(e) => setRunName(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-slate-100"
              />
            </div>

            <div>
              <label className="mb-1 block text-slate-400">Workflow Subtype</label>
              <select
                value={simType}
                onChange={(e) => handleSelectSubtype(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-slate-100"
              >
                {subtypes.map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-slate-400">Solver Engine</label>
              <select
                value={engine}
                onChange={(e) => setEngine(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-slate-100"
              >
                {EXTERNAL_ENGINES_BY_DOMAIN[domain].map((eng) => (
                  <option key={eng.id} value={eng.id}>
                    {eng.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-slate-400">Link CAD Design (Step 4)</label>
                <select
                  value={selectedCadId}
                  onChange={(e) => setSelectedCadId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-2 text-slate-200"
                >
                  <option value="">None</option>
                  {cadDesigns.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} (v{d.version})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-slate-400">Link Circuit (Step 5)</label>
                <select
                  value={selectedCircuitId}
                  onChange={(e) => setSelectedCircuitId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-2 text-slate-200"
                >
                  <option value="">None</option>
                  {circuits.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} (v{c.version})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Dynamic Parameter Inputs */}
            <div className="rounded-xl border border-slate-800 bg-obsidian-950/70 p-3">
              <div className="mb-2 font-mono text-[11px] uppercase tracking-wider text-slate-400">
                Input Parameters
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                {Object.entries(inputs).map(([key, val]) => {
                  if (key === "parts") return null;
                  if (key === "material" || key === "enclosure_material") {
                    return (
                      <div key={key} className="col-span-2">
                        <label className="mb-1 block font-mono text-[11px] text-slate-400">{key}</label>
                        <select
                          value={String(val || "")}
                          onChange={(e) => setInputs((prev) => ({ ...prev, [key]: e.target.value }))}
                          className="w-full rounded-lg border border-slate-700 bg-obsidian-900 px-2.5 py-1.5 text-slate-100"
                        >
                          {(capabilities?.materials || []).map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.name} (Sy={String(m.yield_strength_mpa)} MPa)
                            </option>
                          ))}
                        </select>
                      </div>
                    );
                  }
                  if (key === "boundary_condition") {
                    return (
                      <div key={key} className="col-span-2">
                        <label className="mb-1 block font-mono text-[11px] text-slate-400">{key}</label>
                        <select
                          value={String(val || "")}
                          onChange={(e) => setInputs((prev) => ({ ...prev, [key]: e.target.value }))}
                          className="w-full rounded-lg border border-slate-700 bg-obsidian-900 px-2.5 py-1.5 text-slate-100"
                        >
                          <option value="cantilever_fixed_free">Cantilever (Fixed-Free)</option>
                          <option value="simply_supported">Simply Supported (Pinned Ends)</option>
                          <option value="fixed_both_ends">Fixed Both Ends</option>
                        </select>
                      </div>
                    );
                  }
                  if (typeof val === "boolean") {
                    return (
                      <label key={key} className="flex items-center gap-2 pt-3 font-mono text-[11px] text-slate-300">
                        <input
                          type="checkbox"
                          checked={Boolean(val)}
                          onChange={(e) => setInputs((prev) => ({ ...prev, [key]: e.target.checked }))}
                        />
                        {key}
                      </label>
                    );
                  }
                  return (
                    <div key={key}>
                      <label className="mb-1 block font-mono text-[11px] text-slate-400">{key}</label>
                      <input
                        type={typeof val === "number" ? "number" : "text"}
                        step="any"
                        value={String(val ?? "")}
                        onChange={(e) =>
                          setInputs((prev) => ({
                            ...prev,
                            [key]: typeof val === "number" ? Number(e.target.value) : e.target.value,
                          }))
                        }
                        className="w-full rounded-lg border border-slate-700 bg-obsidian-900 px-2.5 py-1.5 font-mono text-slate-100"
                      />
                    </div>
                  );
                })}
              </div>

              {simType === "cog_stability_analysis" && (
                <div className="mt-3">
                  <label className="mb-1 block font-mono text-[11px] text-slate-400">
                    Mass Parts JSON (or leave empty to pull from Step 4 CAD)
                  </label>
                  <textarea
                    rows={4}
                    value={partsJsonText}
                    onChange={(e) => setPartsJsonText(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-obsidian-900 p-2 font-mono text-[11px] text-slate-100"
                  />
                </div>
              )}
            </div>

            {/* Run / Stop & Progress */}
            <div className="space-y-2 pt-1">
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={running}
                  className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2.5 text-xs font-semibold text-obsidian-950 shadow-gold transition hover:brightness-110 disabled:opacity-50"
                >
                  {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                  {running ? "Executing Solver..." : "Run Simulation"}
                </button>
                <button
                  type="button"
                  onClick={handleStopSimulation}
                  disabled={!running && selectedRun?.status !== "running"}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs font-semibold text-rose-300 disabled:opacity-40"
                >
                  <Square className="h-3.5 w-3.5" />
                  Stop
                </button>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full bg-electric-400 transition-all duration-300"
                  style={{ width: `${running ? progress : selectedRun?.progress_pct || 0}%` }}
                />
              </div>
            </div>
          </div>
        </form>

        {/* Right: Result Visualization, Structured Report & Logs */}
        <div className="panel-surface space-y-4 rounded-2xl p-4 lg:col-span-7">
          {selectedRun ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold text-white">{selectedRun.name}</h2>
                    <span
                      className={`rounded-full px-2 py-0.5 font-mono text-[10px] uppercase ${
                        selectedRun.status === "completed"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : selectedRun.status === "cancelled"
                          ? "bg-amber-500/15 text-amber-300"
                          : "bg-rose-500/15 text-rose-300"
                      }`}
                    >
                      {selectedRun.status}
                    </span>
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                    Solver: {selectedRun.actual_solver || "Pending"} · Real Solver Executed:{" "}
                    {selectedRun.ran_real_solver ? "YES" : "NO"} · {selectedRun.duration_ms ?? 0} ms
                  </p>
                </div>

                {/* Export Artifact Strip */}
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => handleExport("report_md", false)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1 text-[11px] text-slate-200 hover:border-electric-400"
                  >
                    <Download className="h-3 w-3" /> Report .md
                  </button>
                  {activeProject && (
                    <button
                      type="button"
                      onClick={() => handleExport("report_md", true)}
                      className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1 text-[11px] text-gold-300"
                    >
                      <FolderPlus className="h-3 w-3" /> Save to Vault
                    </button>
                  )}
                  {Object.keys(selectedRun.artifacts_json || {}).map((artFmt) => (
                    <button
                      key={artFmt}
                      type="button"
                      onClick={() => handleExport(artFmt, false)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[10px] text-electric-300"
                    >
                      {artFmt}
                    </button>
                  ))}
                </div>
              </div>

              {/* SVG Chart */}
              <SeriesChart series={selectedRun.results_json?.series || []} />

              {/* Metrics Grid */}
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {Object.entries(selectedRun.results_json?.metrics || {}).map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-slate-800 bg-obsidian-950/80 px-3 py-2">
                    <div className="font-mono text-[10px] text-slate-400">{k}</div>
                    <div className="mt-0.5 font-mono text-xs font-semibold text-white">
                      {Array.isArray(v) ? v.join(", ") : String(v)}
                    </div>
                  </div>
                ))}
              </div>

              {/* Structured Report */}
              <div className="space-y-2 rounded-xl border border-slate-800 bg-obsidian-950/70 p-3 text-xs">
                <div className="font-semibold text-gold-300">Engineering Simulation Report</div>
                <p className="text-slate-300">{selectedRun.report_json?.summary}</p>
                {(selectedRun.report_json?.failed_conditions || []).length > 0 && (
                  <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-rose-200">
                    <div className="font-semibold">Failed Conditions</div>
                    <ul className="list-disc pl-4">
                      {selectedRun.report_json.failed_conditions.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {(selectedRun.report_json?.warnings || []).length > 0 && (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-amber-200">
                    <div className="font-semibold">Warnings & Scope Notes</div>
                    <ul className="list-disc pl-4">
                      {selectedRun.report_json.warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {(selectedRun.report_json?.recommended_design_changes || []).length > 0 && (
                  <div className="text-slate-300">
                    <span className="font-semibold text-electric-300">Recommended Changes: </span>
                    {selectedRun.report_json.recommended_design_changes.join(" · ")}
                  </div>
                )}
              </div>

              {/* Solver Logs */}
              <div className="rounded-xl border border-slate-800 bg-obsidian-950/80 p-3">
                <div className="mb-1.5 font-mono text-[11px] text-slate-400">Execution Logs</div>
                <div className="max-h-28 space-y-1 overflow-y-auto font-mono text-[11px] text-slate-300">
                  {(selectedRun.logs_json || []).map((lg, idx) => (
                    <div key={idx}>
                      [{String(lg.step)}] {lg.message}
                    </div>
                  ))}
                </div>
              </div>
            </>
          ) : (
            <div className="flex h-80 flex-col items-center justify-center text-center text-xs text-slate-500">
              <Cpu className="mb-2 h-8 w-8 text-slate-600" />
              Configure a domain & physics model on the left and click Run Simulation.
            </div>
          )}
        </div>
      </div>

      {/* Bottom Split: History/Compare + AI Simulation Assistant */}
      <div className="grid gap-5 lg:grid-cols-12">
        <section className="panel-surface space-y-3 rounded-2xl p-4 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <History className="h-4 w-4 text-electric-300" />
              Simulation History ({runs.length})
            </h2>
            <button
              type="button"
              disabled={compareIds.length < 2}
              onClick={handleCompare}
              className="inline-flex items-center gap-1.5 rounded-lg border border-electric-500/40 bg-electric-500/10 px-3 py-1.5 text-xs font-semibold text-electric-300 disabled:opacity-40"
            >
              <GitCompare className="h-3.5 w-3.5" />
              Compare Selected ({compareIds.length})
            </button>
          </div>

          <div className="max-h-60 space-y-2 overflow-y-auto">
            {runs.map((r) => {
              const checked = compareIds.includes(r.id);
              return (
                <div
                  key={r.id}
                  className={`flex items-center justify-between gap-2 rounded-xl border p-2.5 text-xs ${
                    selectedRun?.id === r.id
                      ? "border-gold-400/60 bg-gold-500/10"
                      : "border-slate-800 bg-obsidian-950/70"
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) =>
                        setCompareIds((prev) =>
                          e.target.checked ? [...prev, r.id].slice(-4) : prev.filter((id) => id !== r.id)
                        )
                      }
                    />
                    <button
                      type="button"
                      onClick={() => setSelectedRun(r)}
                      className="truncate text-left font-medium text-slate-100 hover:text-gold-300"
                    >
                      {r.name}
                      <span className="ml-2 font-mono text-[10px] text-slate-400">
                        {r.domain}/{r.simulation_type} · {r.status}
                      </span>
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteSimulationRun(r.id);
                      setRuns((prev) => prev.filter((item) => item.id !== r.id));
                      if (selectedRun?.id === r.id) setSelectedRun(null);
                    }}
                    className="rounded p-1 text-slate-500 hover:text-rose-400"
                    title="Delete simulation run"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })}
            {runs.length === 0 && (
              <p className="text-xs text-slate-500">No simulation runs recorded yet.</p>
            )}
          </div>

          {compareResult && (
            <div className="overflow-x-auto rounded-xl border border-slate-800 bg-obsidian-950/90 p-3">
              <div className="mb-2 text-xs font-semibold text-gold-300">Run Comparison Matrix</div>
              <table className="w-full text-left font-mono text-[11px]">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-1 pr-3">Metric</th>
                    {compareResult.runs.map((r) => (
                      <th key={r.id} className="py-1 pr-3">
                        {r.name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {compareResult.metric_comparison.map((row) => (
                    <tr key={row.metric} className="border-b border-slate-800/40 text-slate-200">
                      <td className="py-1 pr-3 text-slate-400">{row.metric}</td>
                      {compareResult.runs.map((r) => (
                        <td key={r.id} className="py-1 pr-3">
                          {String(row.values[r.id] ?? "-")}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* AI Simulation Assistant */}
        <section className="panel-surface space-y-3 rounded-2xl p-4 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Bot className="h-4 w-4 text-gold-300" />
              AI Simulation Assistant
            </h2>
            <span
              className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                aiStatus?.configured
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-amber-500/15 text-amber-300"
              }`}
            >
              {aiStatus?.configured ? "AI Connected" : "AI Provider Required"}
            </span>
          </div>
          <p className="text-xs text-slate-400">
            Recommends tests, flags missing parameters, and explains persisted solver outputs without ever fabricating numerical results.
          </p>
          <textarea
            rows={2}
            value={aiGoal}
            onChange={(e) => setAiGoal(e.target.value)}
            placeholder="Describe what you want to validate (e.g., ESP32 enclosure thermal margin & 1.5m drop shock)..."
            className="w-full rounded-xl border border-slate-700 bg-obsidian-950 p-2.5 text-xs text-slate-100"
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={aiLoading || !aiGoal.trim()}
              onClick={handleAiRecommend}
              className="rounded-lg border border-gold-500/40 bg-gold-500/15 px-3 py-1.5 text-xs font-semibold text-gold-300 disabled:opacity-40"
            >
              {aiLoading ? "Thinking..." : "Recommend & Check Params"}
            </button>
            <button
              type="button"
              disabled={aiLoading || !selectedRun}
              onClick={handleAiExplain}
              className="rounded-lg border border-electric-500/40 bg-electric-500/15 px-3 py-1.5 text-xs font-semibold text-electric-300 disabled:opacity-40"
            >
              Explain Selected Run
            </button>
          </div>
          {aiOutput && (
            <div className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-obsidian-950/90 p-3 text-xs text-slate-200">
              {aiOutput}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
