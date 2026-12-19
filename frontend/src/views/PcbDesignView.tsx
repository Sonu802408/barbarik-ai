import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CircuitBoard,
  Download,
  RefreshCw,
  Save,
  ShieldCheck,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { CircuitDesign, PcbCapabilities, ProjectDetail } from "../types";

interface PcbDesignViewProps {
  activeProject: ProjectDetail | null;
  onUpdated?: () => Promise<void>;
}

interface Placement {
  refdes: string;
  name?: string;
  footprint: string;
  x_mm: number;
  y_mm: number;
  rotation_deg?: number;
  layer?: string;
}

export const PcbDesignView: React.FC<PcbDesignViewProps> = ({ activeProject, onUpdated }) => {
  const [caps, setCaps] = useState<PcbCapabilities | null>(null);
  const [circuits, setCircuits] = useState<CircuitDesign[]>([]);
  const [selected, setSelected] = useState<CircuitDesign | null>(null);
  const [draggingRef, setDraggingRef] = useState<string | null>(null);
  const [exportFmt, setExportFmt] = useState("kicad_pcb");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [c, list] = await Promise.all([api.getPcbCapabilities(), api.listCircuits(activeProject?.id)]);
      setCaps(c);
      setCircuits(list.items);
      if (list.items.length > 0) setSelected(list.items[0]);
      else setSelected(null);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to load PCB Studio.");
    }
  }, [activeProject?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const pcb = (selected?.pcb_json || {}) as {
    board_outline_mm?: { width: number; height: number };
    layers?: number;
    placements?: Placement[];
    zones?: Array<{ net: string; layer: string }>;
    routing_status?: string;
  };
  const bw = Number(pcb.board_outline_mm?.width || 65);
  const bh = Number(pcb.board_outline_mm?.height || 45);
  const placements = pcb.placements || [];
  const drc = (selected?.erc_drc_json as { pcb_drc?: { drc_status?: string; errors?: Array<{ message: string }>; warnings?: Array<{ message: string }>; unsupported_checks?: Record<string, string> } })?.pcb_drc;

  const handleSync = async () => {
    if (!selected) return;
    setErrorBanner(null);
    const updated = await api.syncSchematicToPcb(selected.id);
    setSelected(updated);
    setNotice("Synced schematic components & footprints onto PCB board outline (unrouted ratsnest).");
  };

  const handleRunDrc = async () => {
    if (!selected) return;
    setErrorBanner(null);
    const updated = await api.runPcbDrc(selected.id);
    setSelected(updated);
    setNotice("Updated deterministic PCB Engineering Checks.");
  };

  const handleSavePlacement = async () => {
    if (!selected) return;
    const updated = await api.updatePcbLayout(selected.id, selected.pcb_json);
    setSelected(updated);
    setNotice("Saved PCB placement & board constraints.");
  };

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="panel-surface gold-accent-border flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-gold-500/30 bg-gold-500/10 text-gold-300">
            <CircuitBoard className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white">PCB Design & KiCad Integration</h1>
            <p className="text-xs text-slate-400">
              Schematic-to-PCB sync, footprint placement, ground plane, DRC, BOM CSV & KiCad (.kicad_sch/.kicad_pcb) export.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {circuits.length > 0 && (
            <select
              value={selected?.id || ""}
              onChange={(e) => setSelected(circuits.find((c) => c.id === e.target.value) || null)}
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              {circuits.map((c) => (
                <option key={c.id} value={c.id}>{c.name} (v{c.version})</option>
              ))}
            </select>
          )}
          <span className={`rounded-full border px-2.5 py-1 font-mono text-[10px] ${caps?.kicad_cli_installed ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300" : "border-amber-500/40 bg-amber-500/10 text-amber-300"}`}>
            {caps?.kicad_cli_installed ? "kicad-cli Detected" : "kicad-cli Not Installed (Gerber/Drill disabled)"}
          </span>
        </div>
      </div>

      {errorBanner && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">{errorBanner}</div>}
      {notice && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">{notice}</div>}

      {!selected ? (
        <div className="panel-surface rounded-2xl p-6 text-xs text-slate-400">
          Create or save a schematic in <strong className="text-white">Electronics Studio</strong> first, then return here to sync footprints and export KiCad files.
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="panel-surface space-y-3 rounded-2xl p-4 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2">
                <button type="button" onClick={handleSync} className="inline-flex items-center gap-1 rounded-lg bg-electric-500 px-3 py-1.5 font-semibold text-obsidian-950">
                  <RefreshCw className="h-3.5 w-3.5" />
                  Sync from Schematic
                </button>
                <button type="button" onClick={handleSavePlacement} className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-slate-200">
                  <Save className="h-3.5 w-3.5" />
                  Save Placement
                </button>
              </div>
              <span className="font-mono text-[10px] text-amber-300">
                Status: {pcb.routing_status === "unrouted_ratsnest" ? "Unrouted Placement & Ratsnest (Not Auto-Routed)" : String(pcb.routing_status)}
              </span>
            </div>

            <div className="h-[380px] overflow-hidden rounded-xl border border-slate-800 bg-[#040a07]">
              <svg
                className="h-full w-full"
                viewBox={`-10 -10 ${bw + 20} ${bh + 20}`}
                onMouseMove={(e) => {
                  if (!draggingRef) return;
                  const rect = e.currentTarget.getBoundingClientRect();
                  const x = ((e.clientX - rect.left) / rect.width) * (bw + 20) - 10;
                  const y = ((e.clientY - rect.top) / rect.height) * (bh + 20) - 10;
                  setSelected((prev) => {
                    if (!prev) return prev;
                    const nextP = (prev.pcb_json as { placements?: Placement[] }).placements?.map((p) =>
                      p.refdes === draggingRef ? { ...p, x_mm: Number(x.toFixed(1)), y_mm: Number(y.toFixed(1)) } : p
                    );
                    return { ...prev, pcb_json: { ...prev.pcb_json, placements: nextP } };
                  });
                }}
                onMouseUp={() => setDraggingRef(null)}
              >
                {/* Board Outline (Edge.Cuts) */}
                <rect x={0} y={0} width={bw} height={bh} rx={2} fill="#062216" stroke="#eab308" strokeWidth={0.6} />

                {/* Ratsnest airwires between connected nodes */}
                {(selected.schematic_json?.wires || []).map((w) => {
                  const fn = selected.schematic_json.nodes.find((n) => n.id === w.from_node);
                  const tn = selected.schematic_json.nodes.find((n) => n.id === w.to_node);
                  const p1 = placements.find((p) => p.refdes === fn?.refdes);
                  const p2 = placements.find((p) => p.refdes === tn?.refdes);
                  if (!p1 || !p2) return null;
                  return (
                    <line
                      key={w.id}
                      x1={p1.x_mm}
                      y1={p1.y_mm}
                      x2={p2.x_mm}
                      y2={p2.y_mm}
                      stroke="#38bdf8"
                      strokeWidth={0.3}
                      strokeDasharray="1.2 1.2"
                    />
                  );
                })}

                {placements.map((p) => (
                  <g
                    key={p.refdes}
                    transform={`translate(${p.x_mm}, ${p.y_mm})`}
                    onMouseDown={() => setDraggingRef(p.refdes)}
                    className="cursor-move"
                  >
                    <rect x={-5} y={-3.5} width={10} height={7} rx={0.6} fill="#0f172a" stroke="#ef4444" strokeWidth={0.45} />
                    <text x={0} y={1} fill="#f8fafc" fontSize={2.6} textAnchor="middle" fontFamily="monospace">
                      {p.refdes}
                    </text>
                  </g>
                ))}
              </svg>
            </div>
            <div className="text-[10px] text-slate-400">
              Board: {bw} × {bh} mm · {pcb.layers || 2} layers · Drag footprints to update placement (dashed cyan = unrouted ratsnest airwires).
            </div>
          </div>

          <div className="panel-surface space-y-3 rounded-2xl p-4 lg:col-span-5 text-xs">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-1.5 font-bold text-white">
                <ShieldCheck className="h-4 w-4 text-electric-400" />
                PCB Engineering Checks (DRC)
              </h2>
              <button type="button" onClick={handleRunDrc} className="rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1 text-[11px] font-semibold text-gold-300">
                Run DRC
              </button>
            </div>

            {drc && (
              <div className="space-y-1.5 rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-[11px]">
                <div className="font-mono text-gold-300">DRC Status: {drc.drc_status}</div>
                {(drc.errors || []).map((e, i) => (
                  <div key={i} className="text-rose-300">✖ {e.message}</div>
                ))}
                {(drc.warnings || []).map((w, i) => (
                  <div key={i} className="text-amber-300">⚠ {w.message}</div>
                ))}
                {drc.unsupported_checks && (
                  <div className="mt-2 border-t border-slate-800 pt-2 text-[10px] text-slate-400">
                    <div className="font-semibold text-slate-300">Unsupported Physics Checks (Marked Explicitly):</div>
                    {Object.entries(drc.unsupported_checks).map(([k, v]) => (
                      <div key={k}>• {k}: {v}</div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="space-y-2 border-t border-slate-800 pt-2">
              <div className="font-semibold text-white">KiCad & Manufacturing Export</div>
              <select value={exportFmt} onChange={(e) => setExportFmt(e.target.value)} className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-slate-100">
                <option value="kicad_pcb">KiCad Board (.kicad_pcb) — Supported</option>
                <option value="kicad_sch">KiCad Schematic (.kicad_sch) — Supported</option>
                <option value="bom_csv">Bill of Materials (BOM .csv) — Supported</option>
                <option value="gerbers">Gerbers (.zip) — {caps?.kicad_cli_installed ? "Supported via kicad-cli" : "Requires kicad-cli"}</option>
                <option value="drill">Excellon Drill (.zip) — {caps?.kicad_cli_installed ? "Supported via kicad-cli" : "Requires kicad-cli"}</option>
              </select>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    setErrorBanner(null);
                    try {
                      await api.downloadPcbExport(selected.id, exportFmt);
                      setNotice(`Downloaded ${exportFmt}.`);
                    } catch (err) {
                      setErrorBanner(err instanceof ApiError ? err.message : "Export failed.");
                    }
                  }}
                  className="inline-flex items-center justify-center gap-1 rounded-xl bg-gold-500 py-2 font-semibold text-obsidian-950"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download
                </button>
                <button
                  type="button"
                  disabled={!activeProject}
                  onClick={async () => {
                    setErrorBanner(null);
                    try {
                      const f = await api.savePcbExportToProject(selected.id, exportFmt);
                      setNotice(`Saved '${f.original_filename}' to Project Artifact Vault.`);
                      if (onUpdated) await onUpdated();
                    } catch (err) {
                      setErrorBanner(err instanceof ApiError ? err.message : "Save failed.");
                    }
                  }}
                  className="inline-flex items-center justify-center gap-1 rounded-xl border border-electric-500/40 bg-electric-500/15 py-2 font-semibold text-electric-300 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  Save to Vault
                </button>
              </div>
              {!caps?.kicad_cli_installed && (
                <div className="flex items-start gap-1.5 text-[10px] text-amber-300">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  Gerber & Drill generation require KiCad CLI installed on the host. Fake Gerbers are never generated.
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
