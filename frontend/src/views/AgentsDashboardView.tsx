import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  GitBranch,
  Lock,
  MessageSquare,
  Play,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Users,
  XCircle,
} from "lucide-react";
import { api } from "../lib/api";
import type {
  AgentDefinition,
  AgentWorkflowRun,
  AgentWorkflowRunDetail,
  AIProviderStatus,
  ProjectDetail,
} from "../types";

interface AgentsDashboardViewProps {
  activeProject: ProjectDetail | null;
  aiStatus: AIProviderStatus | null;
  onUpdated?: () => Promise<void> | void;
}

type AgentTab = "overview" | "roster" | "conflicts" | "approvals" | "messages" | "audit";

const ARCHETYPE_PRESETS = [
  {
    id: "smart_wearable",
    label: "Smart Wearable",
    goal: "Design a compact wrist-worn BLE health & IMU gesture wearable with 24h battery life and skin-safe thermal profile.",
    enc: "42,36,11.5",
    pcb: "32,28",
    bat: "28,22,4.5",
    mah: 260,
    motor: 0,
    weight: 45,
    supplyV: 3.3,
    sensorV: 3.3,
  },
  {
    id: "small_robot",
    label: "Small Autonomous Robot",
    goal: "Design a 2-wheel autonomous mobile robot with STM32 motor control, obstacle avoidance, and LiPo power distribution.",
    enc: "180,140,75",
    pcb: "95,70",
    bat: "70,38,22",
    mah: 2600,
    motor: 1800,
    weight: 950,
    supplyV: 3.3,
    sensorV: 5.0,
  },
  {
    id: "iot_sensor",
    label: "Sensor-Based IoT Device",
    goal: "Design a Wi-Fi/MQTT environmental air-quality IoT node with ESP32, low-power sleep, and 2-layer PCB.",
    enc: "76,52,26",
    pcb: "58,40",
    bat: "50,34,6",
    mah: 1200,
    motor: 0,
    weight: 120,
    supplyV: 3.3,
    sensorV: 3.3,
  },
  {
    id: "custom_gadget",
    label: "Custom Electronic Gadget",
    goal: "Design a handheld Edge-AI diagnostic controller with ESP32-S3, OLED display, USB-C charging, and custom enclosure.",
    enc: "95,64,28",
    pcb: "70,48",
    bat: "55,36,6.5",
    mah: 1500,
    motor: 0,
    weight: 220,
    supplyV: 3.3,
    sensorV: 3.3,
  },
];

const parseDims = (raw: string, fallback: number[]) => {
  const nums = raw.split(",").map((s) => Number(s.trim())).filter((n) => Number.isFinite(n) && n > 0);
  return nums.length === fallback.length ? nums : fallback;
};

export const AgentsDashboardView: React.FC<AgentsDashboardViewProps> = ({
  activeProject,
  aiStatus,
  onUpdated,
}) => {
  const [agents, setAgents] = useState<AgentDefinition[]>([]);
  const [runs, setRuns] = useState<AgentWorkflowRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<AgentWorkflowRunDetail | null>(null);
  const [tab, setTab] = useState<AgentTab>("overview");

  // Launch form
  const [archetype, setArchetype] = useState("smart_wearable");
  const [goal, setGoal] = useState(ARCHETYPE_PRESETS[0].goal);
  const [encStr, setEncStr] = useState(ARCHETYPE_PRESETS[0].enc);
  const [pcbStr, setPcbStr] = useState(ARCHETYPE_PRESETS[0].pcb);
  const [batStr, setBatStr] = useState(ARCHETYPE_PRESETS[0].bat);
  const [batMah, setBatMah] = useState(ARCHETYPE_PRESETS[0].mah);
  const [motorMa, setMotorMa] = useState(ARCHETYPE_PRESETS[0].motor);
  const [maxWeightG, setMaxWeightG] = useState(ARCHETYPE_PRESETS[0].weight);
  const [supplyV, setSupplyV] = useState(ARCHETYPE_PRESETS[0].supplyV);
  const [sensorV, setSensorV] = useState(ARCHETYPE_PRESETS[0].sensorV);
  const [useAi, setUseAi] = useState(false);

  const [decisionNote, setDecisionNote] = useState("Reviewed engineering tradeoffs and approved.");
  const [running, setRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    try {
      const [defs, runList] = await Promise.all([
        api.listAgentDefinitions(),
        api.listAgentRuns(activeProject?.id),
      ]);
      setAgents(defs);
      setRuns(runList);
      if (runList.length > 0) {
        const targetId = selectedRun?.id && runList.some((r) => r.id === selectedRun.id) ? selectedRun.id : runList[0].id;
        const detail = await api.getAgentRun(targetId);
        setSelectedRun(detail);
      } else {
        setSelectedRun(null);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load Multi-Agent Dashboard.");
    }
  }, [activeProject?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const applyPreset = (presetId: string) => {
    setArchetype(presetId);
    const p = ARCHETYPE_PRESETS.find((x) => x.id === presetId);
    if (p) {
      setGoal(p.goal);
      setEncStr(p.enc);
      setPcbStr(p.pcb);
      setBatStr(p.bat);
      setBatMah(p.mah);
      setMotorMa(p.motor);
      setMaxWeightG(p.weight);
      setSupplyV(p.supplyV);
      setSensorV(p.sensorV);
    }
  };

  const handleLaunchRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) {
      setErrorMsg("Select or create an active project first (multi-agent runs are strictly isolated per project).");
      return;
    }
    setRunning(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const detail = await api.startAgentWorkflow({
        project_id: activeProject.id,
        goal,
        archetype,
        use_ai_enrichment: useAi && Boolean(aiStatus?.configured),
        constraints: {
          enclosure_dims_mm: parseDims(encStr, [95, 64, 28]),
          pcb_dims_mm: parseDims(pcbStr, [70, 48]),
          battery_dims_mm: parseDims(batStr, [55, 36, 6.5]),
          battery_capacity_mah: batMah,
          motor_current_ma: motorMa,
          max_weight_g: maxWeightG,
          supply_voltage_v: supplyV,
          sensor_voltage_v: sensorV,
        },
      });
      setSelectedRun(detail);
      setRuns((prev) => [detail, ...prev.filter((r) => r.id !== detail.id)]);
      setStatusMsg(
        `Multi-agent workflow completed (${detail.tasks.length} tasks, ${detail.conflicts_json.length} conflict(s), status: ${detail.status}).`
      );
      await onUpdated?.();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Agent orchestration failed.");
    } finally {
      setRunning(false);
    }
  };

  const handleDecideApproval = async (approvalId: string, decision: "approved" | "rejected") => {
    if (!selectedRun) return;
    setErrorMsg(null);
    try {
      await api.decideAgentApproval(approvalId, { decision, decision_note: decisionNote });
      const refreshed = await api.getAgentRun(selectedRun.id);
      setSelectedRun(refreshed);
      setStatusMsg(`Approval ${decision}.`);
      await onUpdated?.();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Approval decision failed.");
    }
  };

  const failedTasks = useMemo(
    () => (selectedRun?.tasks || []).filter((t) => t.status === "failed"),
    [selectedRun]
  );
  const pendingApprovals = useMemo(
    () => (selectedRun?.approvals || []).filter((a) => a.status === "pending"),
    [selectedRun]
  );

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {/* Header */}
      <section className="panel-surface gold-accent-border rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 font-mono text-xs text-gold-300">
              <Bot className="h-4 w-4" />
              STEP 9 · MULTI-AGENT AI ENGINEERING SYSTEM
            </div>
            <h1 className="mt-1 text-xl font-bold text-white">
              10-Agent Engineering Orchestrator, Conflict Detector &amp; Approval Console
            </h1>
            <p className="mt-1 text-xs text-slate-400">
              Coordinates Chief, Mechanical, Electronics, PCB, 3D CAD, Simulation, Firmware, AI/Software, Manufacturing &amp; Safety agents with real parallel/sequential execution, tool permission auditing, and human approval gates.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
            <span className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1 text-slate-300">
              Project Scope: {activeProject ? activeProject.name : "No Project Selected"}
            </span>
            <span className="rounded-lg border border-electric-500/30 bg-electric-500/10 px-2.5 py-1 text-electric-200">
              {agents.length} Active Agents
            </span>
          </div>
        </div>
      </section>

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

      {/* Orchestrator Launch Panel */}
      <section className="panel-surface rounded-2xl p-4">
        <form onSubmit={handleLaunchRun} className="space-y-3 text-xs">
          <div className="grid gap-3 md:grid-cols-12">
            <div className="md:col-span-3">
              <label className="mb-1 block text-[11px] text-slate-400">Product Archetype</label>
              <select
                value={archetype}
                onChange={(e) => applyPreset(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-2 text-white"
              >
                {ARCHETYPE_PRESETS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="md:col-span-7">
              <label className="mb-1 block text-[11px] text-slate-400">Engineering Objective</label>
              <input
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-white"
              />
            </div>
            <div className="flex items-end md:col-span-2">
              <button
                type="submit"
                disabled={running || !activeProject}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-2 font-semibold text-obsidian-950 disabled:opacity-40"
              >
                <Play className="h-3.5 w-3.5" /> {running ? "Orchestrating..." : "Run 10 Agents"}
              </button>
            </div>
          </div>

          <div className="grid gap-2 sm:grid-cols-4 lg:grid-cols-8">
            <div>
              <label className="mb-0.5 block text-[10px] text-slate-400">Enclosure (mm)</label>
              <input value={encStr} onChange={(e) => setEncStr(e.target.value)} className="w-full rounded border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white" />
            </div>
            <div>
              <label className="mb-0.5 block text-[10px] text-slate-400">PCB (mm)</label>
              <input value={pcbStr} onChange={(e) => setPcbStr(e.target.value)} className="w-full rounded border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white" />
            </div>
            <div>
              <label className="mb-0.5 block text-[10px] text-slate-400">Battery (mm)</label>
              <input value={batStr} onChange={(e) => setBatStr(e.target.value)} className="w-full rounded border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white" />
            </div>
            <div>
              <label className="mb-0.5 block text-[10px] text-slate-400">Batt (mAh)</label>
              <input type="number" value={batMah} onChange={(e) => setBatMah(Number(e.target.value))} className="w-full rounded border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white" />
            </div>
            <div>
              <label className="mb-0.5 block text-[10px] text-slate-400">Motor (mA)</label>
              <input type="number" value={motorMa} onChange={(e) => setMotorMa(Number(e.target.value))} className="w-full rounded border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white" />
            </div>
            <div>
              <label className="mb-0.5 block text-[10px] text-slate-400">Max Mass (g)</label>
              <input type="number" value={maxWeightG} onChange={(e) => setMaxWeightG(Number(e.target.value))} className="w-full rounded border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white" />
            </div>
            <div>
              <label className="mb-0.5 block text-[10px] text-slate-400">MCU / Sensor (V)</label>
              <div className="flex gap-1">
                <input type="number" step="0.1" value={supplyV} onChange={(e) => setSupplyV(Number(e.target.value))} className="w-1/2 rounded border border-slate-700 bg-obsidian-950 px-1.5 py-1 font-mono text-[11px] text-white" />
                <input type="number" step="0.1" value={sensorV} onChange={(e) => setSensorV(Number(e.target.value))} className="w-1/2 rounded border border-slate-700 bg-obsidian-950 px-1.5 py-1 font-mono text-[11px] text-white" />
              </div>
            </div>
            <div className="flex items-end pb-1">
              <label className="flex items-center gap-1.5 text-[11px] text-slate-300">
                <input
                  type="checkbox"
                  checked={useAi}
                  disabled={!aiStatus?.configured}
                  onChange={(e) => setUseAi(e.target.checked)}
                />
                LLM Synthesis
              </label>
            </div>
          </div>
        </form>

        {runs.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3 text-xs">
            <span className="text-slate-400">Workflow History:</span>
            <select
              value={selectedRun?.id || ""}
              onChange={async (e) => {
                const detail = await api.getAgentRun(e.target.value);
                setSelectedRun(detail);
              }}
              className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-[11px] text-white"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.archetype} · {r.status} · {r.conflicts_json.length} conflict(s) · {r.created_at.slice(0, 19)}
                </option>
              ))}
            </select>
            {selectedRun && selectedRun.status === "running" && (
              <button
                type="button"
                onClick={async () => {
                  const res = await api.cancelAgentRun(selectedRun.id);
                  setSelectedRun(res);
                }}
                className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-2.5 py-1 text-[11px] text-rose-300"
              >
                Cancel Run
              </button>
            )}
          </div>
        )}
      </section>

      {/* Dashboard Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "overview", label: "Tasks & Timeline", icon: GitBranch },
          { id: "roster", label: `Agents (${agents.length})`, icon: Users },
          { id: "conflicts", label: `Conflicts (${selectedRun?.conflicts_json?.length || 0})`, icon: ShieldAlert },
          { id: "approvals", label: `Pending Approvals (${pendingApprovals.length})`, icon: Lock },
          { id: "messages", label: `Messages (${selectedRun?.messages?.length || 0})`, icon: MessageSquare },
          { id: "audit", label: `Audit & Failed (${failedTasks.length})`, icon: Terminal },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as AgentTab)}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                tab === item.id
                  ? "border-gold-400/70 bg-gold-500/15 text-white"
                  : "border-slate-800 bg-obsidian-900 text-slate-300 hover:border-slate-700"
              }`}
            >
              <Icon className="h-3.5 w-3.5 text-electric-300" />
              {item.label}
            </button>
          );
        })}
      </div>

      {/* TAB: ROSTER */}
      {tab === "roster" && (
        <section className="grid gap-3 md:grid-cols-2">
          {agents.map((ag) => (
            <div key={ag.id} className="panel-surface rounded-xl p-4 text-xs">
              <div className="flex items-center justify-between">
                <div className="font-semibold text-gold-300">{ag.name}</div>
                <span className="rounded border border-slate-700 bg-obsidian-950 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                  Stage {ag.stage_order}
                </span>
              </div>
              <div className="text-[11px] text-electric-300">{ag.role}</div>
              <p className="mt-1.5 text-slate-300">{ag.responsibility}</p>
              <div className="mt-2 font-mono text-[10px] text-slate-400">
                Tools: {ag.allowed_tools.join(", ")}
              </div>
              {ag.approval_required_actions.length > 0 && (
                <div className="mt-1 font-mono text-[10px] text-amber-300">
                  Gated Actions: {ag.approval_required_actions.join(", ")}
                </div>
              )}
            </div>
          ))}
        </section>
      )}

      {!selectedRun && tab !== "roster" ? (
        <div className="panel-surface flex h-52 flex-col items-center justify-center rounded-2xl text-xs text-slate-400">
          {activeProject
            ? "Launch the 10-Agent Orchestrator above to run parallel & sequential engineering analysis on this project."
            : "Select an active project from 'My Projects' first to launch a multi-agent engineering run."}
        </div>
      ) : (
        selectedRun && (
          <>
            {/* TAB: TASKS, TIMELINE & RESULTS */}
            {tab === "overview" && (
              <div className="space-y-4">
                <section className="panel-surface rounded-2xl p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="flex items-center gap-1.5 font-semibold text-white">
                      <Clock className="h-4 w-4 text-electric-300" />
                      Execution Timeline ({selectedRun.execution_mode})
                    </span>
                    <span className="font-mono text-[11px] text-gold-300">
                      Status: {selectedRun.status} · API Calls: {selectedRun.api_calls_used} · Tokens: {selectedRun.tokens_used}
                    </span>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-5">
                    {selectedRun.timeline_json.map((st) => (
                      <div key={st.stage} className="rounded-xl border border-slate-800 bg-obsidian-950 p-2.5 text-[11px]">
                        <div className="font-mono font-semibold text-electric-300">
                          Stage {st.stage} ({st.mode})
                        </div>
                        <div className="mt-1 text-slate-300">{st.agents.join(", ")}</div>
                        <div className="mt-1 font-mono text-[10px] text-emerald-300">{st.status}</div>
                      </div>
                    ))}
                  </div>
                </section>

                <section className="grid gap-3 md:grid-cols-2">
                  {selectedRun.tasks.map((t) => (
                    <div key={t.id} className="panel-surface rounded-xl p-3.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-white">{t.agent_id}</span>
                        <span
                          className={`rounded px-2 py-0.5 font-mono text-[10px] uppercase ${
                            t.status === "completed"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : t.status === "failed"
                              ? "bg-rose-500/15 text-rose-300"
                              : "bg-amber-500/15 text-amber-300"
                          }`}
                        >
                          {t.status} · {t.duration_ms}ms · try {t.attempts}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-400">{t.title}</div>
                      <div className="mt-1.5 font-mono text-[10px] text-electric-300">
                        Tools called: {t.tools_called_json.join(", ") || "None"}
                      </div>
                      {t.error_message && (
                        <div className="mt-1.5 rounded bg-rose-500/15 p-1.5 font-mono text-[10px] text-rose-200">
                          {t.error_message}
                        </div>
                      )}
                      <pre className="mt-2 max-h-36 overflow-auto rounded-lg border border-slate-800 bg-obsidian-950 p-2 font-mono text-[10px] text-slate-300">
                        {JSON.stringify(t.output_json, null, 2)}
                      </pre>
                    </div>
                  ))}
                </section>
              </div>
            )}

            {/* TAB: CONFLICTS */}
            {tab === "conflicts" && (
              <section className="panel-surface space-y-3 rounded-2xl p-5 text-xs">
                <h2 className="text-sm font-semibold text-white">Detected Cross-Domain Engineering Conflicts</h2>
                {selectedRun.conflicts_json.length === 0 ? (
                  <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-emerald-200">
                    No dimension, power, thermal, voltage, weight, or DFM conflicts detected for current constraints.
                  </div>
                ) : (
                  selectedRun.conflicts_json.map((cf) => (
                    <div key={cf.id} className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-rose-200">{cf.title}</span>
                        <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[10px] uppercase text-rose-300">
                          {cf.severity} · {cf.involved_agents.join(" vs ")}
                        </span>
                      </div>
                      <p className="text-slate-200">{cf.detail}</p>
                      <div className="text-[11px] text-amber-200">
                        <span className="font-semibold">Presented Alternatives (Requires User Decision):</span>
                        <ul className="mt-1 list-disc pl-5">
                          {cf.alternatives.map((alt, i) => (
                            <li key={i}>{alt}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  ))
                )}
              </section>
            )}

            {/* TAB: HUMAN APPROVALS */}
            {tab === "approvals" && (
              <section className="panel-surface space-y-4 rounded-2xl p-5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold text-white">Human Approval Gates</h2>
                  <input
                    value={decisionNote}
                    onChange={(e) => setDecisionNote(e.target.value)}
                    placeholder="Approval / rejection note..."
                    className="w-72 rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-white"
                  />
                </div>
                {selectedRun.approvals.map((ap) => (
                  <div key={ap.id} className="rounded-xl border border-slate-800 bg-obsidian-950 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="font-semibold text-gold-300">{ap.title}</div>
                        <div className="font-mono text-[10px] text-slate-400">
                          Requested by {ap.requesting_agent} · Action: {ap.action_type}
                        </div>
                      </div>
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[10px] uppercase ${
                          ap.status === "approved"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : ap.status === "rejected"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {ap.status}
                      </span>
                    </div>
                    <p className="mt-2 text-slate-300">{ap.description}</p>
                    {ap.status === "pending" ? (
                      <div className="mt-3 flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleDecideApproval(ap.id, "approved")}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-500/20 border border-emerald-500/40 px-3 py-1.5 font-semibold text-emerald-200"
                        >
                          <ShieldCheck className="h-3.5 w-3.5" /> Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDecideApproval(ap.id, "rejected")}
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-500/20 border border-rose-500/40 px-3 py-1.5 font-semibold text-rose-200"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </button>
                      </div>
                    ) : (
                      <div className="mt-2 font-mono text-[11px] text-slate-400">
                        Decision note: {ap.decision_note || "None"}
                      </div>
                    )}
                  </div>
                ))}
              </section>
            )}

            {/* TAB: INTER-AGENT MESSAGES */}
            {tab === "messages" && (
              <section className="panel-surface space-y-2 rounded-2xl p-5 text-xs">
                <h2 className="mb-2 text-sm font-semibold text-white">
                  Structured Inter-Agent Messages (Project-Isolated: {selectedRun.project_id})
                </h2>
                <div className="max-h-96 space-y-2 overflow-y-auto font-mono text-[11px]">
                  {selectedRun.messages.map((m) => (
                    <div key={m.id} className="rounded-lg border border-slate-800 bg-obsidian-950 p-2.5">
                      <div className="flex justify-between text-electric-300">
                        <span>
                          {m.source_agent} -&gt; {m.target_agent} [{m.message_type}]
                        </span>
                        <span className="text-slate-500">{m.created_at.slice(0, 19)}</span>
                      </div>
                      <div className="mt-1 text-slate-400">
                        Status: {m.status} · Project: {m.project_id}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* TAB: AUDIT LOGS & FAILED TASKS */}
            {tab === "audit" && (
              <section className="panel-surface space-y-4 rounded-2xl p-5 text-xs">
                <div>
                  <h2 className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-white">
                    <Activity className="h-4 w-4 text-gold-300" />
                    Tool Permission, Security &amp; API Usage Audit Logs
                  </h2>
                  <div className="max-h-80 space-y-1.5 overflow-y-auto font-mono text-[11px]">
                    {selectedRun.audit_logs.map((lg) => (
                      <div key={lg.id} className="flex flex-wrap justify-between gap-2 rounded border border-slate-800 bg-obsidian-950 px-2.5 py-1.5">
                        <span className={lg.allowed ? "text-emerald-300" : "text-rose-300"}>
                          [{lg.event_type}] {lg.agent_id} · tool={lg.tool_name || "orchestrator"} · allowed={String(lg.allowed)}
                        </span>
                        <span className="text-slate-500">{lg.created_at.slice(0, 19)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </section>
            )}
          </>
        )
      )}
    </div>
  );
};
