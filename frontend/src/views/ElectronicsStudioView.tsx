import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BatteryCharging,
  BookOpen,
  Calculator,
  Cpu,
  FileText,
  Loader2,
  Plus,
  Redo2,
  Save,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  Undo2,
  Upload,
  Zap,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import type {
  AIProviderStatus,
  CalculationResponse,
  CircuitDesign,
  DatasheetDocument,
  ElectronicComponent,
  ProjectDetail,
  SchematicNode,
  SchematicWire,
} from "../types";

interface ElectronicsStudioViewProps {
  activeProject: ProjectDetail | null;
  aiStatus?: AIProviderStatus | null;
  onUpdated?: () => Promise<void>;
}

type StudioTab = "canvas" | "library" | "ai_wiring" | "calculators" | "datasheets";

const CALCULATOR_DEFS: Array<{
  id: string;
  label: string;
  fields: Array<[string, string, string]>;
}> = [
  {
    id: "ohms_law",
    label: "Ohm's Law (V = I·R)",
    fields: [
      ["voltage_v", "Voltage (V) — leave blank to solve", "5"],
      ["current_a", "Current (A) — leave blank to solve", ""],
      ["resistance_ohm", "Resistance (Ω) — leave blank to solve", "1000"],
    ],
  },
  {
    id: "resistor_network",
    label: "Series & Parallel Resistors",
    fields: [["resistors_csv", "Resistors (Ω, comma-separated)", "1000, 2200, 4700"]],
  },
  {
    id: "voltage_divider",
    label: "Voltage Divider",
    fields: [
      ["v_in_v", "Vin (V)", "5"],
      ["r1_ohm", "Top R1 (Ω)", "10000"],
      ["r2_ohm", "Bottom R2 (Ω)", "20000"],
    ],
  },
  {
    id: "power",
    label: "DC Power (P = V·I)",
    fields: [
      ["voltage_v", "Voltage (V)", "12"],
      ["current_a", "Current (A)", "0.8"],
    ],
  },
  {
    id: "led_resistor",
    label: "LED Series Resistor",
    fields: [
      ["supply_v", "Supply V (V)", "5"],
      ["led_vf_v", "LED Vf (V)", "2.1"],
      ["led_current_ma", "Target If (mA)", "15"],
    ],
  },
  {
    id: "battery_capacity",
    label: "Battery Runtime & Capacity",
    fields: [
      ["capacity_mah", "Capacity (mAh)", "2500"],
      ["avg_load_ma", "Average Load (mA)", "120"],
      ["nominal_v", "Nominal Voltage (V)", "3.7"],
    ],
  },
  {
    id: "regulator_efficiency",
    label: "Regulator Efficiency & Heat",
    fields: [
      ["v_in_v", "Vin (V)", "5"],
      ["v_out_v", "Vout (V)", "3.3"],
      ["load_current_ma", "Load Current (mA)", "350"],
      ["regulator_type", "Type (ldo | buck)", "ldo"],
    ],
  },
  {
    id: "rc_circuit",
    label: "RC Time Constant & Cutoff",
    fields: [
      ["resistance_ohm", "Resistance (Ω)", "10000"],
      ["capacitance_uf", "Capacitance (µF)", "0.1"],
    ],
  },
  {
    id: "motor_current",
    label: "Motor Current Estimation",
    fields: [
      ["mechanical_power_w", "Mechanical Power (W)", "15"],
      ["voltage_v", "Motor Supply (V)", "12"],
      ["motor_efficiency", "Efficiency (0.1–0.98)", "0.75"],
    ],
  },
  {
    id: "trace_width",
    label: "PCB Trace Width (IPC-2221)",
    fields: [
      ["current_a", "Current (A)", "2.0"],
      ["temp_rise_c", "Allowed ΔT (°C)", "10"],
      ["copper_oz", "Copper (oz)", "1"],
      ["layer", "Layer (external | internal)", "external"],
    ],
  },
];

const SNAP = 20;
const snap = (v: number) => Math.round(v / SNAP) * SNAP;

export const ElectronicsStudioView: React.FC<ElectronicsStudioViewProps> = ({
  activeProject,
  aiStatus,
  onUpdated,
}) => {
  const [tab, setTab] = useState<StudioTab>("canvas");
  const [circuits, setCircuits] = useState<CircuitDesign[]>([]);
  const [activeCircuit, setActiveCircuit] = useState<CircuitDesign | null>(null);
  const [circuitName, setCircuitName] = useState("Main Electronics Schematic");
  const [nodes, setNodes] = useState<SchematicNode[]>([]);
  const [wires, setWires] = useState<SchematicWire[]>([]);
  const [undoStack, setUndoStack] = useState<Array<{ nodes: SchematicNode[]; wires: SchematicWire[] }>>([]);
  const [redoStack, setRedoStack] = useState<Array<{ nodes: SchematicNode[]; wires: SchematicWire[] }>>([]);

  // Canvas interactions
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [draggingNodeId, setDraggingNodeId] = useState<string | null>(null);
  const [pendingWireStart, setPendingWireStart] = useState<{ nodeId: string; pin: string } | null>(null);
  const [wireNetName, setWireNetName] = useState("SIG_NET");
  const [saving, setSaving] = useState(false);

  // Component Library
  const [components, setComponents] = useState<ElectronicComponent[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [catFilter, setCatFilter] = useState("");
  const [compSearch, setCompSearch] = useState("");
  const [showAddComp, setShowAddComp] = useState(false);
  const [newComp, setNewComp] = useState({
    category: "resistor",
    name: "",
    manufacturer: "",
    part_number: "",
    package: "0603",
    footprint: "Resistor_SMD:R_0603_1608Metric",
    source_reference: "",
  });

  // AI Circuit & Wiring
  const [aiCircuitPrompt, setAiCircuitPrompt] = useState("");
  const [aiCircuitResult, setAiCircuitResult] = useState<Record<string, unknown> | null>(null);
  const [wiringBoard, setWiringBoard] = useState("ESP32");
  const [wiringDevices, setWiringDevices] = useState("BME280 sensor, SSD1306 OLED, 18650 Li-Ion battery + BQ24075");
  const [wiringResult, setWiringResult] = useState<Record<string, unknown> | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  // Calculators & Power Safety
  const [calcId, setCalcId] = useState("led_resistor");
  const [calcInputs, setCalcInputs] = useState<Record<string, string>>({
    supply_v: "5",
    led_vf_v: "2.1",
    led_current_ma: "15",
  });
  const [calcResult, setCalcResult] = useState<CalculationResponse | null>(null);
  const [safetyForm, setSafetyForm] = useState({
    chemistry: "li_ion",
    battery_voltage_v: 3.7,
    nominal_current_ma: 180,
    peak_current_ma: 600,
    capacity_mah: 2500,
    has_bms_protection: true,
    has_ntc_thermistor: true,
    has_fuse_or_ptc: true,
    regulator_type: "buck",
    system_rail_v: 3.3,
  });
  const [safetyResult, setSafetyResult] = useState<Record<string, unknown> | null>(null);

  // Datasheets
  const [datasheets, setDatasheets] = useState<DatasheetDocument[]>([]);
  const [selectedDs, setSelectedDs] = useState<DatasheetDocument | null>(null);
  const [activePage, setActivePage] = useState(1);
  const [uploadingDs, setUploadingDs] = useState(false);

  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const commitGraph = useCallback(
    (nextNodes: SchematicNode[], nextWires: SchematicWire[]) => {
      setUndoStack((u) => [...u.slice(-24), { nodes, wires }]);
      setRedoStack([]);
      setNodes(nextNodes);
      setWires(nextWires);
    },
    [nodes, wires]
  );

  const loadAll = useCallback(async () => {
    try {
      const [cRes, compRes, dsRes] = await Promise.all([
        api.listCircuits(activeProject?.id),
        api.listElectronicComponents(),
        api.listDatasheets(activeProject?.id),
      ]);
      setCircuits(cRes.items);
      if (cRes.items.length > 0) {
        const cur = cRes.items[0];
        setActiveCircuit(cur);
        setCircuitName(cur.name);
        setNodes(cur.schematic_json?.nodes || []);
        setWires(cur.schematic_json?.wires || []);
      } else {
        setActiveCircuit(null);
        setNodes([]);
        setWires([]);
      }
      setComponents(compRes.items);
      setCategories(compRes.categories);
      setDatasheets(dsRes.items);
      if (dsRes.items.length > 0) setSelectedDs(dsRes.items[0]);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to load Electronics Studio.");
    }
  }, [activeProject?.id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    const t = setTimeout(() => {
      api
        .listElectronicComponents({
          category: catFilter || undefined,
          search: compSearch.trim() || undefined,
        })
        .then((res) => setComponents(res.items))
        .catch(() => {});
    }, 180);
    return () => clearTimeout(t);
  }, [catFilter, compSearch]);

  const handleSaveCircuit = async () => {
    setSaving(true);
    setErrorBanner(null);
    setNotice(null);
    try {
      let saved: CircuitDesign;
      if (activeCircuit) {
        saved = await api.updateCircuit(activeCircuit.id, {
          name: circuitName.trim() || activeCircuit.name,
          schematic_json: { nodes, wires },
        });
      } else {
        saved = await api.createCircuit({
          name: circuitName.trim() || "New Circuit",
          project_id: activeProject?.id,
          schematic_json: nodes.length > 0 ? { nodes, wires } : {},
        });
      }
      setActiveCircuit(saved);
      setNodes(saved.schematic_json?.nodes || []);
      setWires(saved.schematic_json?.wires || []);
      setCircuits((prev) => {
        const exists = prev.some((c) => c.id === saved.id);
        return exists ? prev.map((c) => (c.id === saved.id ? saved : c)) : [saved, ...prev];
      });
      setNotice(`Saved "${saved.name}" (v${saved.version}) and ran ERC.`);
      if (onUpdated) await onUpdated();
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to save circuit.");
    } finally {
      setSaving(false);
    }
  };

  const handleRunErc = async () => {
    if (!activeCircuit) {
      setErrorBanner("Save the circuit first to run server-side pin validation & ERC.");
      return;
    }
    try {
      const updated = await api.updateCircuit(activeCircuit.id, { schematic_json: { nodes, wires } });
      const ercRes = await api.runCircuitErc(updated.id);
      setActiveCircuit(ercRes);
      setNotice(`ERC finished: ${String(ercRes.erc_drc_json?.erc_status || "DONE")}`);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "ERC failed.");
    }
  };

  const handlePlaceComponent = (comp: ElectronicComponent) => {
    const id = `node_${Date.now()}_${Math.floor(Math.random() * 1000)}`;
    const prefix = comp.category === "resistor" ? "R" : comp.category === "capacitor" ? "C" : "U";
    const newNode: SchematicNode = {
      id,
      refdes: `${prefix}${nodes.length + 1}`,
      name: comp.name,
      category: comp.category,
      symbol_type: comp.symbol_type,
      value: comp.part_number || comp.name,
      package: comp.package,
      footprint: comp.footprint,
      x: snap(140 + (nodes.length % 4) * 160),
      y: snap(100 + Math.floor(nodes.length / 4) * 140),
      pins: comp.pins_json,
      ratings: comp.ratings_json,
    };
    commitGraph([...nodes, newNode], wires);
    setSelectedNodeId(id);
    setTab("canvas");
  };

  const handlePinClick = (nodeId: string, pin: string) => {
    if (!pendingWireStart) {
      setPendingWireStart({ nodeId, pin });
      return;
    }
    if (pendingWireStart.nodeId === nodeId && pendingWireStart.pin === pin) {
      setPendingWireStart(null);
      return;
    }
    const newWire: SchematicWire = {
      id: `w_${Date.now()}`,
      from_node: pendingWireStart.nodeId,
      from_pin: pendingWireStart.pin,
      to_node: nodeId,
      to_pin: pin,
      net_name: wireNetName.trim() || `NET_${wires.length + 1}`,
      signal_type: wireNetName.toUpperCase().includes("GND")
        ? "ground"
        : wireNetName.toUpperCase().includes("3V") || wireNetName.toUpperCase().includes("5V")
        ? "power"
        : "signal",
    };
    commitGraph(nodes, [...wires, newWire]);
    setPendingWireStart(null);
  };

  const handleCalculate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorBanner(null);
    try {
      const payloadInputs: Record<string, unknown> = {};
      if (calcId === "resistor_network") {
        payloadInputs.resistors_ohm = (calcInputs.resistors_csv || "")
          .split(",")
          .map((x) => Number(x.trim()))
          .filter((n) => Number.isFinite(n) && n > 0);
      } else {
        for (const [k, v] of Object.entries(calcInputs)) {
          if (v === "") continue;
          payloadInputs[k] = ["regulator_type", "layer"].includes(k) ? v : Number(v);
        }
      }
      setCalcResult(await api.runElectricalCalculation(calcId, payloadInputs));
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Calculation failed.");
    }
  };

  const handlePowerSafety = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorBanner(null);
    try {
      setSafetyResult(await api.analyzePowerSafety(safetyForm));
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Power safety check failed.");
    }
  };

  const selectedNode = useMemo(() => nodes.find((n) => n.id === selectedNodeId) || null, [nodes, selectedNodeId]);
  const ercData = activeCircuit?.erc_drc_json as
    | { erc_status?: string; errors?: Array<{ message: string }>; warnings?: Array<{ message: string }> }
    | undefined;

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="panel-surface gold-accent-border flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-electric-500/30 bg-electric-500/10 text-electric-300">
            <Zap className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white">Electronics & Circuit Design Studio</h1>
            <p className="text-xs text-slate-400">
              Schematic capture, 20-category component vault, pin ERC, 10 electrical calculators, power safety & PDF datasheets.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {circuits.length > 0 && (
            <select
              value={activeCircuit?.id || ""}
              onChange={(e) => {
                const c = circuits.find((x) => x.id === e.target.value);
                if (c) {
                  setActiveCircuit(c);
                  setCircuitName(c.name);
                  setNodes(c.schematic_json?.nodes || []);
                  setWires(c.schematic_json?.wires || []);
                }
              }}
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              {circuits.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} (v{c.version})
                </option>
              ))}
            </select>
          )}
          <input
            type="text"
            value={circuitName}
            onChange={(e) => setCircuitName(e.target.value)}
            className="w-44 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-white"
          />
          <button
            type="button"
            disabled={saving}
            onClick={handleSaveCircuit}
            className="inline-flex items-center gap-1 rounded-xl bg-electric-500 px-3 py-1.5 text-xs font-semibold text-obsidian-950 hover:bg-electric-400"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            Save Circuit
          </button>
        </div>
      </div>

      {errorBanner && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">{errorBanner}</div>}
      {notice && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">{notice}</div>}

      <div className="flex flex-wrap gap-1.5">
        {(
          [
            ["canvas", "Schematic Canvas", Activity],
            ["library", "Component Library", Cpu],
            ["ai_wiring", "AI Circuit & Wiring", Sparkles],
            ["calculators", "Calculators & Power Safety", Calculator],
            ["datasheets", "Datasheets", FileText],
          ] as const
        ).map(([id, label, Icon]) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium ${
              tab === id
                ? "border-electric-500/40 bg-electric-500/15 text-electric-300"
                : "border-slate-800 bg-obsidian-900 text-slate-300"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: INTERACTIVE SCHEMATIC CANVAS */}
      {tab === "canvas" && (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="panel-surface flex flex-col rounded-2xl p-3 lg:col-span-8 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={undoStack.length === 0}
                  onClick={() => {
                    const prev = undoStack[undoStack.length - 1];
                    setRedoStack((r) => [...r, { nodes, wires }]);
                    setNodes(prev.nodes);
                    setWires(prev.wires);
                    setUndoStack((u) => u.slice(0, -1));
                  }}
                  className="rounded border border-slate-800 p-1 text-slate-300 disabled:opacity-40"
                >
                  <Undo2 className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  disabled={redoStack.length === 0}
                  onClick={() => {
                    const nxt = redoStack[redoStack.length - 1];
                    setUndoStack((u) => [...u, { nodes, wires }]);
                    setNodes(nxt.nodes);
                    setWires(nxt.wires);
                    setRedoStack((r) => r.slice(0, -1));
                  }}
                  className="rounded border border-slate-800 p-1 text-slate-300 disabled:opacity-40"
                >
                  <Redo2 className="h-3.5 w-3.5" />
                </button>
                <button type="button" onClick={() => setZoom((z) => Math.min(z + 0.15, 2))} className="rounded border border-slate-800 p-1 text-slate-300">
                  <ZoomIn className="h-3.5 w-3.5" />
                </button>
                <button type="button" onClick={() => setZoom((z) => Math.max(z - 0.15, 0.5))} className="rounded border border-slate-800 p-1 text-slate-300">
                  <ZoomOut className="h-3.5 w-3.5" />
                </button>
                <input
                  type="text"
                  value={wireNetName}
                  onChange={(e) => setWireNetName(e.target.value)}
                  placeholder="Net name"
                  className="w-24 rounded border border-slate-800 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-electric-300"
                />
                {pendingWireStart && (
                  <span className="font-mono text-[10px] text-gold-300">
                    Click target pin to connect from {pendingWireStart.pin}
                  </span>
                )}
              </div>

              <button
                type="button"
                onClick={handleRunErc}
                className="rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1 text-[11px] font-semibold text-gold-300"
              >
                Run Pin Validation & ERC
              </button>
            </div>

            <div className="relative h-[430px] overflow-hidden rounded-xl border border-slate-800 bg-[#05080f]">
              <svg
                className="h-full w-full select-none"
                viewBox={`${-pan.x} ${-pan.y} ${720 / zoom} ${430 / zoom}`}
                onMouseMove={(e) => {
                  if (!draggingNodeId) return;
                  const rect = e.currentTarget.getBoundingClientRect();
                  const sx = ((e.clientX - rect.left) / rect.width) * (720 / zoom) - pan.x;
                  const sy = ((e.clientY - rect.top) / rect.height) * (430 / zoom) - pan.y;
                  setNodes((prev) =>
                    prev.map((n) => (n.id === draggingNodeId ? { ...n, x: snap(sx - 60), y: snap(sy - 20) } : n))
                  );
                }}
                onMouseUp={() => setDraggingNodeId(null)}
              >
                <defs>
                  <pattern id="schGrid" width={SNAP} height={SNAP} patternUnits="userSpaceOnUse">
                    <path d={`M ${SNAP} 0 L 0 0 0 ${SNAP}`} fill="none" stroke="#111b2d" strokeWidth="1" />
                  </pattern>
                </defs>
                <rect x={-1000} y={-1000} width={3000} height={3000} fill="url(#schGrid)" />

                {/* Wires */}
                {wires.map((w) => {
                  const fn = nodes.find((n) => n.id === w.from_node);
                  const tn = nodes.find((n) => n.id === w.to_node);
                  if (!fn || !tn) return null;
                  const fIdx = Math.max(0, fn.pins.findIndex((p) => p.pin === w.from_pin || p.name === w.from_pin));
                  const tIdx = Math.max(0, tn.pins.findIndex((p) => p.pin === w.to_pin || p.name === w.to_pin));
                  const x1 = fn.x + 140;
                  const y1 = fn.y + 34 + fIdx * 18;
                  const x2 = tn.x;
                  const y2 = tn.y + 34 + tIdx * 18;
                  const mx = (x1 + x2) / 2;
                  const color = w.signal_type === "power" ? "#f59e0b" : w.signal_type === "ground" ? "#10b981" : "#38bdf8";
                  return (
                    <g key={w.id}>
                      <path d={`M ${x1} ${y1} L ${mx} ${y1} L ${mx} ${y2} L ${x2} ${y2}`} fill="none" stroke={color} strokeWidth={2} />
                      <text x={mx} y={(y1 + y2) / 2 - 4} fill={color} fontSize={9} textAnchor="middle" fontFamily="monospace">
                        {w.net_name}
                      </text>
                    </g>
                  );
                })}

                {/* Component Symbols */}
                {nodes.map((node) => {
                  const h = Math.max(54, 34 + node.pins.length * 18);
                  const isSel = node.id === selectedNodeId;
                  return (
                    <g key={node.id} transform={`translate(${node.x}, ${node.y})`}>
                      <rect
                        width={140}
                        height={h}
                        rx={8}
                        fill="#0f172a"
                        stroke={isSel ? "#38bdf8" : "#334155"}
                        strokeWidth={isSel ? 2 : 1.2}
                        onMouseDown={() => {
                          setSelectedNodeId(node.id);
                          setDraggingNodeId(node.id);
                        }}
                        className="cursor-move"
                      />
                      <text x={8} y={16} fill="#f7dc88" fontSize={10} fontWeight="bold" fontFamily="monospace">
                        {node.refdes} · {node.value.slice(0, 14)}
                      </text>
                      {node.pins.map((pin, pIdx) => {
                        const py = 34 + pIdx * 18;
                        const activeStart = pendingWireStart?.nodeId === node.id && pendingWireStart?.pin === pin.pin;
                        return (
                          <g key={pin.pin}>
                            <circle
                              cx={0}
                              cy={py}
                              r={4.5}
                              fill={activeStart ? "#f59e0b" : "#38bdf8"}
                              className="cursor-pointer"
                              onClick={(e) => {
                                e.stopPropagation();
                                handlePinClick(node.id, pin.pin);
                              }}
                            />
                            <circle
                              cx={140}
                              cy={py}
                              r={4.5}
                              fill={activeStart ? "#f59e0b" : "#38bdf8"}
                              className="cursor-pointer"
                              onClick={(e) => {
                                e.stopPropagation();
                                handlePinClick(node.id, pin.pin);
                              }}
                            />
                            <text x={10} y={py + 3} fill="#cbd5e1" fontSize={9} fontFamily="monospace">
                              {pin.pin} ({pin.voltage})
                            </text>
                          </g>
                        );
                      })}
                    </g>
                  );
                })}
              </svg>
            </div>
            <div className="flex justify-between text-[10px] text-slate-500">
              <span>Drag components on 20px snap grid · Click blue pin dots to wire two pins</span>
              <div className="flex gap-2">
                <button type="button" onClick={() => setPan((p) => ({ ...p, x: p.x + 40 }))}>Pan ←</button>
                <button type="button" onClick={() => setPan((p) => ({ ...p, x: p.x - 40 }))}>Pan →</button>
              </div>
            </div>
          </div>

          {/* Right: Properties & ERC */}
          <div className="panel-surface space-y-3 rounded-2xl p-3.5 lg:col-span-4 text-xs">
            <h2 className="font-semibold text-white">Component Properties & ERC</h2>
            {selectedNode ? (
              <div className="space-y-2 rounded-xl border border-slate-800 bg-obsidian-950 p-3">
                <div className="flex justify-between">
                  <span className="font-mono text-gold-300">{selectedNode.refdes}</span>
                  <button
                    type="button"
                    onClick={() => {
                      commitGraph(
                        nodes.filter((n) => n.id !== selectedNode.id),
                        wires.filter((w) => w.from_node !== selectedNode.id && w.to_node !== selectedNode.id)
                      );
                      setSelectedNodeId(null);
                    }}
                    className="text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <input
                  value={selectedNode.value}
                  onChange={(e) =>
                    setNodes((prev) => prev.map((n) => (n.id === selectedNode.id ? { ...n, value: e.target.value } : n)))
                  }
                  className="w-full rounded border border-slate-800 bg-obsidian-900 px-2 py-1 text-xs text-white"
                />
                <input
                  value={selectedNode.footprint}
                  onChange={(e) =>
                    setNodes((prev) => prev.map((n) => (n.id === selectedNode.id ? { ...n, footprint: e.target.value } : n)))
                  }
                  placeholder="KiCad Footprint"
                  className="w-full rounded border border-slate-800 bg-obsidian-900 px-2 py-1 font-mono text-[10px] text-electric-300"
                />
              </div>
            ) : (
              <p className="text-[11px] text-slate-400">Select a symbol on the canvas or add parts from Component Library.</p>
            )}

            <div className="space-y-1.5 border-t border-slate-800 pt-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">ERC / Pin Validation</span>
                <span className="font-mono text-[10px] text-gold-300">{ercData?.erc_status || "NOT RUN"}</span>
              </div>
              {(ercData?.errors || []).map((e, i) => (
                <div key={i} className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2 text-[11px] text-rose-200">
                  {e.message}
                </div>
              ))}
              {(ercData?.warnings || []).map((w, i) => (
                <div key={i} className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-200">
                  {w.message}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: 20-CATEGORY COMPONENT LIBRARY */}
      {tab === "library" && (
        <div className="panel-surface space-y-3 rounded-2xl p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2 flex-1">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  value={compSearch}
                  onChange={(e) => setCompSearch(e.target.value)}
                  placeholder="Search part number, manufacturer, package..."
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-1.5 pl-8 pr-3 text-xs text-slate-100"
                />
              </div>
              <select
                value={catFilter}
                onChange={(e) => setCatFilter(e.target.value)}
                className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="">All 20 Categories</option>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {c.replace(/_/g, " ")}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={() => setShowAddComp((s) => !s)}
              className="inline-flex items-center gap-1 rounded-xl bg-gold-500 px-3 py-1.5 text-xs font-semibold text-obsidian-950"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Component
            </button>
          </div>

          {showAddComp && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                await api.createElectronicComponent(newComp);
                setShowAddComp(false);
                const res = await api.listElectronicComponents();
                setComponents(res.items);
              }}
              className="grid gap-2 rounded-xl border border-gold-500/30 bg-obsidian-950 p-3 text-xs sm:grid-cols-3"
            >
              <select value={newComp.category} onChange={(e) => setNewComp({ ...newComp, category: e.target.value })} className="rounded border border-slate-800 bg-obsidian-900 px-2 py-1.5 text-white">
                {categories.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
              <input required placeholder="Component Name" value={newComp.name} onChange={(e) => setNewComp({ ...newComp, name: e.target.value })} className="rounded border border-slate-800 bg-obsidian-900 px-2 py-1.5 text-white" />
              <input placeholder="Manufacturer" value={newComp.manufacturer} onChange={(e) => setNewComp({ ...newComp, manufacturer: e.target.value })} className="rounded border border-slate-800 bg-obsidian-900 px-2 py-1.5 text-white" />
              <input placeholder="Part Number" value={newComp.part_number} onChange={(e) => setNewComp({ ...newComp, part_number: e.target.value })} className="rounded border border-slate-800 bg-obsidian-900 px-2 py-1.5 text-white" />
              <input placeholder="KiCad Footprint" value={newComp.footprint} onChange={(e) => setNewComp({ ...newComp, footprint: e.target.value })} className="rounded border border-slate-800 bg-obsidian-900 px-2 py-1.5 text-white" />
              <input required placeholder="Datasheet / Source Reference" value={newComp.source_reference} onChange={(e) => setNewComp({ ...newComp, source_reference: e.target.value })} className="rounded border border-slate-800 bg-obsidian-900 px-2 py-1.5 text-white" />
              <button type="submit" className="rounded-lg bg-gold-500 px-3 py-1.5 font-semibold text-obsidian-950 sm:col-span-3">Save Verified Component</button>
            </form>
          )}

          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {components.map((comp) => (
              <div key={comp.id} className="rounded-xl border border-slate-800 bg-obsidian-950/90 p-3 text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[10px] uppercase text-gold-300">
                    {comp.category}
                  </span>
                  <button
                    type="button"
                    onClick={() => handlePlaceComponent(comp)}
                    className="rounded-lg border border-electric-500/40 bg-electric-500/10 px-2 py-0.5 text-[10px] font-semibold text-electric-300"
                  >
                    + Place on Canvas
                  </button>
                </div>
                <div className="font-semibold text-white">{comp.name}</div>
                <div className="font-mono text-[10px] text-slate-400">
                  {comp.manufacturer} · {comp.part_number} · {comp.package}
                </div>
                <div className="text-[10px] text-electric-300 truncate">Source: {comp.source_reference}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: AI CIRCUIT & WIRING DIAGRAM GENERATOR */}
      {tab === "ai_wiring" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setAiBusy(true);
              setErrorBanner(null);
              try {
                const res = await api.generateCircuitWithAi({
                  prompt: aiCircuitPrompt,
                  project_id: activeProject?.id,
                });
                setAiCircuitResult(res);
                await loadAll();
              } catch (err) {
                setErrorBanner(err instanceof ApiError ? err.message : "AI circuit generation failed.");
              } finally {
                setAiBusy(false);
              }
            }}
            className="panel-surface space-y-3 rounded-2xl p-4 text-xs"
          >
            <h2 className="text-sm font-bold text-white">AI Circuit Generation</h2>
            {!aiStatus?.configured && (
              <div className="flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-amber-200">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                {aiStatus?.setup_hint}
              </div>
            )}
            <textarea
              rows={4}
              required
              value={aiCircuitPrompt}
              onChange={(e) => setAiCircuitPrompt(e.target.value)}
              placeholder="Describe the circuit (e.g., ESP32 + BME280 + OLED + USB-C Li-Ion charger with 3.3V buck)..."
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-slate-100"
            />
            <button type="submit" disabled={aiBusy || aiCircuitPrompt.trim().length < 5} className="w-full rounded-xl bg-electric-500 py-2 font-semibold text-obsidian-950">
              {aiBusy ? "Synthesizing Circuit..." : "Generate Circuit Architecture"}
            </button>
            {aiCircuitResult && (
              <pre className="max-h-60 overflow-auto rounded-lg bg-obsidian-950 p-2 text-[10px] text-slate-300">
                {JSON.stringify(aiCircuitResult, null, 2)}
              </pre>
            )}
          </form>

          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setAiBusy(true);
              setErrorBanner(null);
              try {
                setWiringResult(
                  await api.generateWiringDiagram({
                    board_type: wiringBoard,
                    target_devices: wiringDevices,
                    project_id: activeProject?.id,
                  })
                );
              } catch (err) {
                setErrorBanner(err instanceof ApiError ? err.message : "Wiring diagram generation failed.");
              } finally {
                setAiBusy(false);
              }
            }}
            className="panel-surface space-y-3 rounded-2xl p-4 text-xs"
          >
            <h2 className="text-sm font-bold text-white">Board & Module Wiring Diagram Generator</h2>
            <select value={wiringBoard} onChange={(e) => setWiringBoard(e.target.value)} className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-slate-100">
              <option value="Arduino Uno">Arduino</option>
              <option value="ESP32">ESP32</option>
              <option value="STM32">STM32</option>
              <option value="Raspberry Pi">Raspberry Pi</option>
              <option value="Custom Electronic Board">Custom Electronic Board</option>
            </select>
            <textarea
              rows={3}
              required
              value={wiringDevices}
              onChange={(e) => setWiringDevices(e.target.value)}
              className="w-full rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-slate-100"
            />
            <button type="submit" disabled={aiBusy} className="w-full rounded-xl bg-gold-500 py-2 font-semibold text-obsidian-950">
              {aiBusy ? "Generating..." : "Generate Pin-to-Pin Wiring Table"}
            </button>
            {wiringResult && (
              <pre className="max-h-60 overflow-auto rounded-lg bg-obsidian-950 p-2 text-[10px] text-slate-300">
                {JSON.stringify(wiringResult, null, 2)}
              </pre>
            )}
          </form>
        </div>
      )}

      {/* TAB 4: 10 ELECTRICAL CALCULATORS & POWER SAFETY */}
      {tab === "calculators" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <form onSubmit={handleCalculate} className="panel-surface space-y-3 rounded-2xl p-4 text-xs">
            <h2 className="flex items-center gap-2 text-sm font-bold text-white">
              <Calculator className="h-4 w-4 text-electric-400" />
              Electrical Engineering Calculators (10)
            </h2>
            <select
              value={calcId}
              onChange={(e) => {
                const next = e.target.value;
                setCalcId(next);
                const def = CALCULATOR_DEFS.find((d) => d.id === next);
                const init: Record<string, string> = {};
                def?.fields.forEach(([k, , dv]) => {
                  init[k] = dv;
                });
                setCalcInputs(init);
                setCalcResult(null);
              }}
              className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-slate-100"
            >
              {CALCULATOR_DEFS.map((d) => (
                <option key={d.id} value={d.id}>{d.label}</option>
              ))}
            </select>

            <div className="grid gap-2 sm:grid-cols-2">
              {CALCULATOR_DEFS.find((d) => d.id === calcId)?.fields.map(([k, lbl]) => (
                <label key={k} className="space-y-1">
                  <span className="text-[11px] text-slate-400">{lbl}</span>
                  <input
                    type="text"
                    value={calcInputs[k] ?? ""}
                    onChange={(e) => setCalcInputs((p) => ({ ...p, [k]: e.target.value }))}
                    className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-slate-100"
                  />
                </label>
              ))}
            </div>
            <button type="submit" className="w-full rounded-xl bg-electric-500 py-2 font-semibold text-obsidian-950">
              Calculate
            </button>

            {calcResult && (
              <div className="space-y-2 rounded-xl border border-slate-800 bg-obsidian-950 p-3">
                <div className="font-mono text-[11px] text-gold-300">Formula: {calcResult.formula}</div>
                {Object.entries(calcResult.results).map(([k, v]) => (
                  <div key={k} className="flex justify-between border-b border-slate-800/60 py-1">
                    <span className="text-slate-400">{k}</span>
                    <span className="font-mono font-semibold text-white">{v} {calcResult.units[k] || ""}</span>
                  </div>
                ))}
                {calcResult.warnings.map((w, i) => (
                  <div key={i} className="text-[11px] text-amber-300">⚠ {w}</div>
                ))}
              </div>
            )}
          </form>

          <form onSubmit={handlePowerSafety} className="panel-surface space-y-3 rounded-2xl p-4 text-xs">
            <h2 className="flex items-center gap-2 text-sm font-bold text-white">
              <BatteryCharging className="h-4 w-4 text-gold-400" />
              Power Budget & Battery Safety Analyzer
            </h2>
            <div className="grid grid-cols-2 gap-2">
              <select value={safetyForm.chemistry} onChange={(e) => setSafetyForm({ ...safetyForm, chemistry: e.target.value })} className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-white">
                <option value="li_ion">Li-Ion (3.6/3.7V)</option>
                <option value="lipo">LiPo Pouch</option>
                <option value="lifepo4">LiFePO4 (3.2V)</option>
                <option value="nimh">NiMH</option>
                <option value="usb_5v">USB 5V</option>
              </select>
              <input type="number" step={0.1} value={safetyForm.battery_voltage_v} onChange={(e) => setSafetyForm({ ...safetyForm, battery_voltage_v: Number(e.target.value) })} placeholder="Voltage V" className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-white" />
              <input type="number" value={safetyForm.nominal_current_ma} onChange={(e) => setSafetyForm({ ...safetyForm, nominal_current_ma: Number(e.target.value) })} placeholder="Nominal mA" className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-white" />
              <input type="number" value={safetyForm.peak_current_ma} onChange={(e) => setSafetyForm({ ...safetyForm, peak_current_ma: Number(e.target.value) })} placeholder="Peak mA" className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-white" />
              <input type="number" value={safetyForm.capacity_mah} onChange={(e) => setSafetyForm({ ...safetyForm, capacity_mah: Number(e.target.value) })} placeholder="Capacity mAh" className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-white" />
              <select value={safetyForm.regulator_type} onChange={(e) => setSafetyForm({ ...safetyForm, regulator_type: e.target.value })} className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-white">
                <option value="buck">Switching Buck</option>
                <option value="ldo">Linear LDO</option>
                <option value="boost">Boost</option>
              </select>
            </div>
            <div className="flex flex-wrap gap-3 text-[11px] text-slate-300">
              <label className="flex items-center gap-1"><input type="checkbox" checked={safetyForm.has_bms_protection} onChange={(e) => setSafetyForm({ ...safetyForm, has_bms_protection: e.target.checked })} />BMS/PCM</label>
              <label className="flex items-center gap-1"><input type="checkbox" checked={safetyForm.has_ntc_thermistor} onChange={(e) => setSafetyForm({ ...safetyForm, has_ntc_thermistor: e.target.checked })} />NTC Temp</label>
              <label className="flex items-center gap-1"><input type="checkbox" checked={safetyForm.has_fuse_or_ptc} onChange={(e) => setSafetyForm({ ...safetyForm, has_fuse_or_ptc: e.target.checked })} />Fuse/PTC</label>
            </div>
            <button type="submit" className="w-full rounded-xl bg-gold-500 py-2 font-semibold text-obsidian-950">
              Analyze Power & Battery Safety
            </button>
            {safetyResult && (
              <div className="space-y-1.5 rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-[11px]">
                <div className="flex items-center justify-between font-semibold">
                  <span className="text-white">Safety Status</span>
                  <span className={safetyResult.safety_status === "ACTION_REQUIRED" ? "text-rose-400" : "text-emerald-400"}>
                    {String(safetyResult.safety_status)}
                  </span>
                </div>
                <div className="text-slate-300">Runtime est.: {String(safetyResult.estimated_runtime_hours ?? "N/A")} h · Fuse: {String(safetyResult.recommended_fuse_or_ptc_a)} A</div>
                <div className="text-slate-400">{String(safetyResult.recommended_charging_method)}</div>
                {(safetyResult.critical_safety_alerts as string[] || []).map((a, i) => (
                  <div key={i} className="rounded bg-rose-500/15 p-1.5 text-rose-200"><ShieldAlert className="mr-1 inline h-3.5 w-3.5" />{a}</div>
                ))}
              </div>
            )}
          </form>
        </div>
      )}

      {/* TAB 5: DATASHEET PDF UPLOAD & PAGE-LINKED EXTRACTOR */}
      {tab === "datasheets" && (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="panel-surface space-y-3 rounded-2xl p-4 lg:col-span-5 text-xs">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-white">Component Datasheets (PDF)</h2>
              <label className="inline-flex cursor-pointer items-center gap-1 rounded-xl bg-electric-500 px-3 py-1.5 font-semibold text-obsidian-950">
                <Upload className="h-3.5 w-3.5" />
                {uploadingDs ? "Parsing..." : "Upload PDF"}
                <input
                  type="file"
                  accept=".pdf"
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (!f) return;
                    setUploadingDs(true);
                    try {
                      const doc = await api.uploadDatasheet(f, activeProject?.id);
                      setDatasheets((prev) => [doc, ...prev]);
                      setSelectedDs(doc);
                      setActivePage(1);
                    } catch (err) {
                      setErrorBanner(err instanceof ApiError ? err.message : "PDF upload failed.");
                    } finally {
                      setUploadingDs(false);
                      e.target.value = "";
                    }
                  }}
                  className="hidden"
                />
              </label>
            </div>
            <div className="space-y-1.5">
              {datasheets.map((ds) => (
                <button
                  key={ds.id}
                  type="button"
                  onClick={() => {
                    setSelectedDs(ds);
                    setActivePage(1);
                  }}
                  className={`w-full rounded-xl border p-2.5 text-left ${
                    selectedDs?.id === ds.id ? "border-electric-500/40 bg-electric-500/10" : "border-slate-800 bg-obsidian-950"
                  }`}
                >
                  <div className="font-semibold text-white">{ds.filename}</div>
                  <div className="text-[10px] text-slate-400">
                    {ds.page_count} pages · {ds.extracted_specs_json.length} extracted specs
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="panel-surface space-y-3 rounded-2xl p-4 lg:col-span-7 text-xs">
            {!selectedDs ? (
              <div className="py-10 text-center text-slate-400">
                <BookOpen className="mx-auto mb-2 h-7 w-7 text-slate-600" />
                Upload a PDF datasheet to extract specifications linked to source pages.
              </div>
            ) : (
              <>
                <h3 className="font-bold text-white">{selectedDs.filename} — Extracted Specifications</h3>
                <div className="max-h-48 space-y-1.5 overflow-y-auto">
                  {selectedDs.extracted_specs_json.map((sp, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => setActivePage(sp.page_number)}
                      className="flex w-full items-start justify-between gap-2 rounded-lg border border-slate-800 bg-obsidian-950 p-2 text-left hover:border-electric-500/40"
                    >
                      <div>
                        <span className="font-semibold text-gold-300">{sp.spec_name}:</span>{" "}
                        <span className="font-mono text-white">{sp.value}</span>
                        <div className="text-[10px] text-slate-400">{sp.excerpt}</div>
                      </div>
                      <span className="shrink-0 rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[10px] text-electric-300">
                        Page {sp.page_number}
                      </span>
                    </button>
                  ))}
                </div>
                <div className="space-y-1 border-t border-slate-800 pt-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-300">Page {activePage} Viewer</span>
                    <div className="flex gap-1">
                      <button type="button" disabled={activePage <= 1} onClick={() => setActivePage((p) => p - 1)} className="rounded border border-slate-800 px-2 py-0.5 disabled:opacity-40">Prev</button>
                      <button type="button" disabled={activePage >= selectedDs.page_count} onClick={() => setActivePage((p) => p + 1)} className="rounded border border-slate-800 px-2 py-0.5 disabled:opacity-40">Next</button>
                    </div>
                  </div>
                  <pre className="max-h-52 overflow-auto whitespace-pre-wrap rounded-lg bg-obsidian-950 p-2.5 text-[11px] text-slate-300">
                    {selectedDs.pages_text_json.find((p) => p.page_number === activePage)?.text || "No extractable text on this page."}
                  </pre>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
