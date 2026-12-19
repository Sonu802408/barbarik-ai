import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Boxes,
  Calculator,
  CheckCircle2,
  ClipboardList,
  Download,
  Factory,
  FileSpreadsheet,
  FolderPlus,
  Layers,
  PackageCheck,
  Plus,
  Printer,
  RefreshCw,
  Save,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  Trash2,
  Wrench,
} from "lucide-react";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import { api, ApiError } from "../lib/api";
import type {
  BomItem,
  CadDesign,
  CircuitDesign,
  ManufacturingCapabilities,
  ManufacturingPlan,
  ProjectDetail,
  SupplierCatalogItem,
} from "../types";

interface ManufacturingLabViewProps {
  activeProject: ProjectDetail | null;
  onUpdated?: () => Promise<void> | void;
}

type MfgTab = "bom" | "cost" | "materials" | "dfm" | "print3d" | "suppliers" | "docs";

const CURRENCIES = ["USD", "EUR", "INR", "GBP", "JPY"] as const;

export const ManufacturingLabView: React.FC<ManufacturingLabViewProps> = ({
  activeProject,
  onUpdated,
}) => {
  const [caps, setCaps] = useState<ManufacturingCapabilities | null>(null);
  const [plans, setPlans] = useState<ManufacturingPlan[]>([]);
  const [selectedPlan, setSelectedPlan] = useState<ManufacturingPlan | null>(null);
  const [suppliers, setSuppliers] = useState<SupplierCatalogItem[]>([]);
  const [cadList, setCadList] = useState<CadDesign[]>([]);
  const [cirList, setCirList] = useState<CircuitDesign[]>([]);

  const [tab, setTab] = useState<MfgTab>("bom");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // New plan form
  const [newName, setNewName] = useState("Pilot Manufacturing Plan");
  const [newCurrency, setNewCurrency] = useState("USD");
  const [newQty, setNewQty] = useState(25);
  const [newMethod, setNewMethod] = useState("fdm_3d_printing");
  const [newMaterial, setNewMaterial] = useState("abs");
  const [newCadId, setNewCadId] = useState("");
  const [newCirId, setNewCirId] = useState("");

  // Editable BOM & Cost state
  const [draftBom, setDraftBom] = useState<BomItem[]>([]);
  const [newBomRow, setNewBomRow] = useState<Partial<BomItem>>({
    part_number: "",
    component_name: "",
    description: "",
    category: "electronics",
    quantity: 1,
    manufacturer: "",
    supplier: "Indicative Estimate",
    unit_price: 1.0,
    price_status: "estimated",
    availability: "Unverified",
  });

  // Cost calculator controls
  const [calcCurrency, setCalcCurrency] = useState("USD");
  const [calcQty, setCalcQty] = useState(10);
  const [ovrPcb, setOvrPcb] = useState<string>("");
  const [ovrBattery, setOvrBattery] = useState<string>("");
  const [ovrEnclosure, setOvrEnclosure] = useState<string>("");
  const [ovrAssembly, setOvrAssembly] = useState<string>("");
  const [ovrNre, setOvrNre] = useState<string>("");
  const [ovrPackaging, setOvrPackaging] = useState<string>("");
  const [ovrShipping, setOvrShipping] = useState<string>("");
  const [ovrTesting, setOvrTesting] = useState<string>("");

  // 3D Print slicer controls
  const [printerProfile, setPrinterProfile] = useState("prusa_mk4");
  const [printMaterial, setPrintMaterial] = useState("petg");
  const [layerHeight, setLayerHeight] = useState(0.2);
  const [infillPct, setInfillPct] = useState(20);
  const [supportsEnabled, setSupportsEnabled] = useState(true);
  const [nozzleTemp, setNozzleTemp] = useState(240);
  const [bedTemp, setBedTemp] = useState(80);

  // Supplier controls
  const [supSearch, setSupSearch] = useState("");
  const [supVerifiedOnly, setSupVerifiedOnly] = useState(false);
  const [supForm, setSupForm] = useState({
    supplier_name: "DigiKey Electronics",
    product_name: "",
    manufacturer: "",
    manufacturer_part_number: "",
    category: "electronics",
    unit_price: "2.50",
    currency: "USD",
    price_verified: true,
    moq: 1,
    lead_time_days: 5,
    availability_status: "in_stock_verified",
    datasheet_url: "",
    product_url: "",
    notes: "",
  });

  const loadAll = useCallback(async () => {
    try {
      const [c, pRes, supRes, cads, cirs] = await Promise.all([
        api.getManufacturingCapabilities(),
        api.listManufacturingPlans(activeProject?.id),
        api.listSuppliers(),
        api.listCadDesigns(activeProject?.id),
        api.listCircuits(activeProject?.id),
      ]);
      setCaps(c);
      setPlans(pRes.items);
      setSuppliers(supRes);
      setCadList(cads.items);
      setCirList(cirs.items);
      if (pRes.items.length > 0) {
        const first = pRes.items[0];
        setSelectedPlan((prev) => pRes.items.find((x) => x.id === prev?.id) || first);
      } else {
        setSelectedPlan(null);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load Manufacturing Lab.");
    }
  }, [activeProject?.id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (selectedPlan) {
      setDraftBom(selectedPlan.bom_items_json || []);
      setCalcCurrency(selectedPlan.currency);
      setCalcQty(selectedPlan.production_quantity);
    } else {
      setDraftBom([]);
    }
  }, [selectedPlan]);

  const refreshSuppliers = async (searchVal = supSearch, verOnly = supVerifiedOnly) => {
    try {
      const list = await api.listSuppliers({
        search: searchVal || undefined,
        verified_only: verOnly,
      });
      setSuppliers(list);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Supplier search failed.");
    }
  };

  const handleCreatePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await api.createManufacturingPlan({
        name: newName.trim() || "Manufacturing Plan",
        project_id: activeProject?.id || null,
        cad_design_id: newCadId || null,
        circuit_design_id: newCirId || null,
        currency: newCurrency,
        production_quantity: newQty,
        primary_method: newMethod,
        enclosure_material: newMaterial,
        auto_populate_from_project: true,
      });
      setPlans((prev) => [created, ...prev]);
      setSelectedPlan(created);
      setStatusMsg(`Created manufacturing plan '${created.name}' (${created.bom_items_json.length} BOM items).`);
      await onUpdated?.();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create plan.");
    }
  };

  const syncUpdatedPlan = async (updated: ManufacturingPlan, msg: string) => {
    setSelectedPlan(updated);
    setPlans((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    setStatusMsg(msg);
    await onUpdated?.();
  };

  const handleSaveBom = async (itemsToSave: BomItem[] = draftBom) => {
    if (!selectedPlan) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await api.updateManufacturingPlan(selectedPlan.id, {
        bom_items_json: itemsToSave,
      });
      await syncUpdatedPlan(updated, "BOM saved & production cost recalculated.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save BOM.");
    }
  };

  const handleAddBomRow = () => {
    if (!newBomRow.part_number?.trim() || !newBomRow.component_name?.trim()) {
      setErrorMsg("Part number and component name are required.");
      return;
    }
    const qty = Math.max(1, Number(newBomRow.quantity || 1));
    const unitPrice = Math.max(0, Number(newBomRow.unit_price || 0));
    const nextRow: BomItem = {
      id: Math.random().toString(36).slice(2, 10),
      part_number: newBomRow.part_number.trim(),
      component_name: newBomRow.component_name.trim(),
      description: String(newBomRow.description || ""),
      category: String(newBomRow.category || "electronics"),
      quantity: qty,
      manufacturer: String(newBomRow.manufacturer || "TBD"),
      supplier: String(newBomRow.supplier || "Indicative Estimate"),
      unit_price: unitPrice,
      total_price: Number((qty * unitPrice).toFixed(2)),
      price_status: newBomRow.price_status === "verified" ? "verified" : "estimated",
      currency: selectedPlan?.currency || "USD",
      datasheet_url: String(newBomRow.datasheet_url || ""),
      availability: String(newBomRow.availability || "Unverified"),
      alternative_parts: [],
    };
    const next = [...draftBom, nextRow];
    setDraftBom(next);
    setNewBomRow({
      part_number: "",
      component_name: "",
      description: "",
      category: "electronics",
      quantity: 1,
      manufacturer: "",
      supplier: "Indicative Estimate",
      unit_price: 1.0,
      price_status: "estimated",
      availability: "Unverified",
    });
  };

  const handleApplyCostCalc = async () => {
    if (!selectedPlan) return;
    setErrorMsg(null);
    setStatusMsg(null);
    const numOrNull = (v: string) => (v.trim() === "" ? null : Number(v));
    try {
      const updated = await api.updateManufacturingPlan(selectedPlan.id, {
        currency: calcCurrency,
        production_quantity: calcQty,
        cost_overrides: {
          currency: calcCurrency,
          production_quantity: calcQty,
          pcb_cost_per_unit: numOrNull(ovrPcb),
          battery_cost_per_unit: numOrNull(ovrBattery),
          enclosure_cost_per_unit: numOrNull(ovrEnclosure),
          assembly_cost_per_unit: numOrNull(ovrAssembly),
          manufacturing_nre_cost: numOrNull(ovrNre),
          packaging_cost_per_unit: numOrNull(ovrPackaging),
          shipping_estimate_total: numOrNull(ovrShipping),
          testing_cost_total: numOrNull(ovrTesting),
        },
      });
      await syncUpdatedPlan(updated, `Cost breakdown updated (${calcQty} units @ ${calcCurrency}).`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Cost calculation failed.");
    }
  };

  const handleSelectMethodOrMaterial = async (methodId?: string, materialId?: string) => {
    if (!selectedPlan) return;
    setErrorMsg(null);
    try {
      const updated = await api.updateManufacturingPlan(selectedPlan.id, {
        ...(methodId ? { primary_method: methodId } : {}),
        ...(materialId ? { enclosure_material: materialId } : {}),
      });
      await syncUpdatedPlan(updated, "Updated manufacturing method/material and re-evaluated DFM.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Update failed.");
    }
  };

  const handleRun3DPrint = async (strictSlicer: boolean) => {
    if (!selectedPlan) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await api.run3dPrintSlice(selectedPlan.id, {
        printer_profile: printerProfile,
        material_id: printMaterial,
        layer_height_mm: layerHeight,
        infill_pct: infillPct,
        supports_enabled: supportsEnabled,
        nozzle_temp_c: nozzleTemp,
        bed_temp_c: bedTemp,
        strict_slicer_gcode: strictSlicer,
      });
      await syncUpdatedPlan(updated, "3D print profile & filament/time estimate updated.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "3D print workflow failed.");
    }
  };

  const cost = (selectedPlan?.cost_breakdown_json || {}) as Record<string, unknown>;
  const print3d = (selectedPlan?.print_3d_json || {}) as Record<string, unknown>;
  const docs = (selectedPlan?.documentation_json || {}) as Record<string, unknown>;
  const prodPlan = (docs.production_plan || {}) as Record<string, unknown>;

  const verifiedCount = useMemo(
    () => draftBom.filter((b) => b.price_status === "verified").length,
    [draftBom]
  );

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {/* Header & Slicer / Pricing Honesty Strip */}
      <section className="panel-surface gold-accent-border rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 font-mono text-xs text-gold-300">
              <Factory className="h-4 w-4" />
              STEP 8 · MANUFACTURING, BOM &amp; PRODUCT COSTING STUDIO
            </div>
            <h1 className="mt-1 text-xl font-bold text-white">
              BOM Builder, Multi-Currency Costing, DFM Checks, Slicer &amp; Procurement
            </h1>
            <p className="mt-1 text-xs text-slate-400">
              Converts CAD, PCB, and project components into production-ready BOMs, verified vs. estimated cost splits, geometry DFM checks, 3D print workflows, and exportable manufacturing packages.
            </p>
          </div>
          {caps && (
            <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
              {Object.entries(caps.slicers).map(([k, v]) => (
                <span
                  key={k}
                  className={`rounded border px-2 py-1 ${
                    v.installed
                      ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                      : "border-slate-700 bg-obsidian-950 text-slate-400"
                  }`}
                >
                  {k}: {v.installed ? "INSTALLED" : "NOT INSTALLED"}
                </span>
              ))}
            </div>
          )}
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

      {/* Top Plan Selector & Creator Bar */}
      <section className="panel-surface rounded-2xl p-4">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="md:col-span-4">
            <label className="mb-1 block text-xs text-slate-400">Active Manufacturing Plan</label>
            <div className="flex gap-2">
              <select
                value={selectedPlan?.id || ""}
                onChange={(e) => {
                  const found = plans.find((p) => p.id === e.target.value) || null;
                  setSelectedPlan(found);
                }}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-xs text-white"
              >
                {plans.length === 0 && <option value="">No manufacturing plans yet</option>}
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.production_quantity}x · {p.currency})
                  </option>
                ))}
              </select>
              {selectedPlan && (
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteManufacturingPlan(selectedPlan.id);
                    const rest = plans.filter((p) => p.id !== selectedPlan.id);
                    setPlans(rest);
                    setSelectedPlan(rest[0] || null);
                  }}
                  className="rounded-lg border border-slate-700 px-2.5 text-slate-400 hover:text-rose-400"
                  title="Delete Plan"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          <form onSubmit={handleCreatePlan} className="grid gap-2 sm:grid-cols-6 md:col-span-8">
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Plan Name</label>
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-2 text-xs text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Method</label>
              <select
                value={newMethod}
                onChange={(e) => setNewMethod(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-2 text-xs text-white"
              >
                {(caps?.methods || []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Material</label>
              <select
                value={newMaterial}
                onChange={(e) => setNewMaterial(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-2 text-xs text-white"
              >
                {(caps?.materials || []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Qty / Currency</label>
              <div className="flex gap-1">
                <input
                  type="number"
                  min={1}
                  value={newQty}
                  onChange={(e) => setNewQty(Math.max(1, Number(e.target.value)))}
                  className="w-16 rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-2 font-mono text-xs text-white"
                />
                <select
                  value={newCurrency}
                  onChange={(e) => setNewCurrency(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-1.5 py-2 font-mono text-xs text-white"
                >
                  {CURRENCIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Link CAD / PCB</label>
              <div className="space-y-1">
                <select
                  value={newCadId}
                  onChange={(e) => setNewCadId(e.target.value)}
                  className="w-full rounded border border-slate-700 bg-obsidian-950 px-1.5 py-0.5 text-[10px] text-slate-200"
                >
                  <option value="">No CAD</option>
                  {cadList.map((c) => (
                    <option key={c.id} value={c.id}>
                      CAD: {c.name}
                    </option>
                  ))}
                </select>
                <select
                  value={newCirId}
                  onChange={(e) => setNewCirId(e.target.value)}
                  className="w-full rounded border border-slate-700 bg-obsidian-950 px-1.5 py-0.5 text-[10px] text-slate-200"
                >
                  <option value="">No PCB</option>
                  {cirList.map((c) => (
                    <option key={c.id} value={c.id}>
                      PCB: {c.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                className="inline-flex w-full items-center justify-center gap-1 rounded-lg bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-2 text-xs font-semibold text-obsidian-950"
              >
                <Plus className="h-3.5 w-3.5" /> Create Plan
              </button>
            </div>
          </form>
        </div>
      </section>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "bom", label: "Overview & BOM", icon: FileSpreadsheet },
          { id: "cost", label: "Cost Calculator & Planning", icon: Calculator },
          { id: "materials", label: "Materials & Methods", icon: Layers },
          { id: "dfm", label: "DFM Inspection", icon: Wrench },
          { id: "print3d", label: "3D Printing & Slicer", icon: Printer },
          { id: "suppliers", label: "Suppliers & Quotes", icon: ShoppingCart },
          { id: "docs", label: "Production Docs & Export", icon: ClipboardList },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as MfgTab)}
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

      {!selectedPlan && tab !== "materials" && tab !== "suppliers" ? (
        <div className="panel-surface flex h-56 flex-col items-center justify-center rounded-2xl text-xs text-slate-400">
          Create a Manufacturing Plan above to auto-generate a Bill of Materials, run geometry DFM checks, calculate multi-currency production costs, and export production documents.
        </div>
      ) : (
        <>
          {/* TAB 1: OVERVIEW & BILL OF MATERIALS */}
          {tab === "bom" && selectedPlan && (
            <div className="space-y-4">
              {/* Product Overview KPI Strip */}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="panel-surface rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">Total Estimated Cost ({selectedPlan.production_quantity}x)</div>
                  <div className="mt-1 font-mono text-lg font-bold text-gold-300">
                    {String(cost.currency_symbol || "$")}
                    {String(cost.total_estimated_cost ?? 0)} {selectedPlan.currency}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Unit: {String(cost.currency_symbol || "$")}
                    {String(cost.estimated_unit_cost ?? 0)} / unit
                  </div>
                </div>
                <div className="panel-surface rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">BOM Price Verification</div>
                  <div className="mt-1 font-mono text-lg font-bold text-white">
                    {verifiedCount} / {draftBom.length} Verified
                  </div>
                  <div className="text-[11px] text-amber-300">
                    {draftBom.length - verifiedCount} indicative estimate item(s)
                  </div>
                </div>
                <div className="panel-surface rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">Primary Process &amp; Material</div>
                  <div className="mt-1 font-mono text-sm font-semibold text-electric-300">
                    {selectedPlan.primary_method}
                  </div>
                  <div className="text-[11px] text-slate-400">Material: {selectedPlan.enclosure_material}</div>
                </div>
                <div className="panel-surface rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">DFM Status</div>
                  <div
                    className={`mt-1 font-mono text-lg font-bold ${
                      selectedPlan.dfm_report_json?.overall_status === "FAIL"
                        ? "text-rose-400"
                        : selectedPlan.dfm_report_json?.overall_status === "PASS"
                        ? "text-emerald-400"
                        : "text-amber-300"
                    }`}
                  >
                    {selectedPlan.dfm_report_json?.overall_status || "PENDING"}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {selectedPlan.dfm_report_json?.geometry_analyzed ? "CAD Geometry Inspected" : "Heuristic Rules"}
                  </div>
                </div>
              </div>

              {/* BOM Table */}
              <section className="panel-surface space-y-3 rounded-2xl p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-white">Bill of Materials (Part List)</h2>
                    <p className="text-[11px] text-slate-400">
                      Estimated and verified prices are tracked separately. Add distributor quotes in the Suppliers tab and click Sync.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        const updated = await api.syncManufacturingSuppliers(selectedPlan.id);
                        await syncUpdatedPlan(updated, "Synced BOM against verified supplier quotes.");
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-electric-500/40 bg-electric-500/15 px-3 py-1.5 text-xs font-semibold text-electric-200"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Sync Verified Suppliers
                    </button>
                    <button
                      type="button"
                      onClick={() => handleSaveBom(draftBom)}
                      className="inline-flex items-center gap-1 rounded-lg bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-1.5 text-xs font-semibold text-obsidian-950"
                    >
                      <Save className="h-3.5 w-3.5" /> Save &amp; Recalculate
                    </button>
                    <button
                      type="button"
                      onClick={() => api.downloadManufacturingExport(selectedPlan.id, "bom_csv")}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-xs text-slate-200"
                    >
                      <Download className="h-3.5 w-3.5" /> Export CSV
                    </button>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                        <th className="py-2 pr-2">Part #</th>
                        <th className="py-2 pr-2">Component</th>
                        <th className="py-2 pr-2">Category</th>
                        <th className="py-2 pr-2">Qty</th>
                        <th className="py-2 pr-2">Manufacturer / Supplier</th>
                        <th className="py-2 pr-2">Unit ({selectedPlan.currency})</th>
                        <th className="py-2 pr-2">Status</th>
                        <th className="py-2 pr-2">Availability / Alts</th>
                        <th className="py-2"></th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {draftBom.map((item, idx) => (
                        <tr key={`${item.part_number}-${idx}`} className="align-top">
                          <td className="py-2 pr-2 font-mono text-[11px] text-electric-300">
                            {item.part_number}
                          </td>
                          <td className="py-2 pr-2">
                            <div className="font-medium text-white">{item.component_name}</div>
                            <div className="text-[10px] text-slate-400">{item.description}</div>
                            {item.datasheet_url && (
                              <a
                                href={item.datasheet_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-[10px] text-electric-400 underline"
                              >
                                Datasheet
                              </a>
                            )}
                          </td>
                          <td className="py-2 pr-2 font-mono text-[11px] text-slate-300">{item.category}</td>
                          <td className="py-2 pr-2">
                            <input
                              type="number"
                              min={1}
                              value={item.quantity}
                              onChange={(e) => {
                                const q = Math.max(1, Number(e.target.value));
                                setDraftBom((prev) =>
                                  prev.map((row, i) =>
                                    i === idx
                                      ? { ...row, quantity: q, total_price: Number((q * row.unit_price).toFixed(2)) }
                                      : row
                                  )
                                );
                              }}
                              className="w-14 rounded border border-slate-700 bg-obsidian-950 px-1.5 py-1 font-mono text-xs text-white"
                            />
                          </td>
                          <td className="py-2 pr-2 text-[11px]">
                            <div className="text-slate-300">{item.manufacturer || "TBD"}</div>
                            <div className="text-slate-500">{item.supplier}</div>
                          </td>
                          <td className="py-2 pr-2">
                            <input
                              type="number"
                              step="0.01"
                              min={0}
                              value={item.unit_price}
                              onChange={(e) => {
                                const up = Math.max(0, Number(e.target.value));
                                setDraftBom((prev) =>
                                  prev.map((row, i) =>
                                    i === idx
                                      ? { ...row, unit_price: up, total_price: Number((up * row.quantity).toFixed(2)) }
                                      : row
                                  )
                                );
                              }}
                              className="w-20 rounded border border-slate-700 bg-obsidian-950 px-1.5 py-1 font-mono text-xs text-white"
                            />
                          </td>
                          <td className="py-2 pr-2">
                            <select
                              value={item.price_status}
                              onChange={(e) => {
                                const st = e.target.value === "verified" ? "verified" : "estimated";
                                setDraftBom((prev) =>
                                  prev.map((row, i) => (i === idx ? { ...row, price_status: st } : row))
                                );
                              }}
                              className={`rounded border px-1.5 py-1 font-mono text-[10px] uppercase ${
                                item.price_status === "verified"
                                  ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                                  : "border-amber-500/40 bg-amber-500/15 text-amber-300"
                              }`}
                            >
                              <option value="estimated">estimated</option>
                              <option value="verified">verified</option>
                            </select>
                          </td>
                          <td className="py-2 pr-2 text-[10px] text-slate-400">
                            <div>{item.availability}</div>
                            {item.alternative_parts?.length > 0 && (
                              <div className="text-slate-500">Alts: {item.alternative_parts.join(", ")}</div>
                            )}
                          </td>
                          <td className="py-2">
                            <button
                              type="button"
                              onClick={() => setDraftBom((prev) => prev.filter((_, i) => i !== idx))}
                              className="rounded p-1 text-slate-500 hover:text-rose-400"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Add BOM line item */}
                <div className="grid gap-2 border-t border-slate-800 pt-3 sm:grid-cols-6">
                  <input
                    value={newBomRow.part_number || ""}
                    onChange={(e) => setNewBomRow({ ...newBomRow, part_number: e.target.value })}
                    placeholder="Part # (MPN)"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-xs text-white"
                  />
                  <input
                    value={newBomRow.component_name || ""}
                    onChange={(e) => setNewBomRow({ ...newBomRow, component_name: e.target.value })}
                    placeholder="Component Name"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 text-xs text-white"
                  />
                  <select
                    value={newBomRow.category || "electronics"}
                    onChange={(e) => setNewBomRow({ ...newBomRow, category: e.target.value })}
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 text-xs text-white"
                  >
                    <option value="electronics">electronics</option>
                    <option value="mechanical">mechanical</option>
                    <option value="pcb">pcb</option>
                    <option value="battery">battery</option>
                    <option value="enclosure">enclosure</option>
                  </select>
                  <input
                    type="number"
                    min={1}
                    value={newBomRow.quantity || 1}
                    onChange={(e) => setNewBomRow({ ...newBomRow, quantity: Number(e.target.value) })}
                    placeholder="Qty"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-xs text-white"
                  />
                  <input
                    type="number"
                    step="0.01"
                    min={0}
                    value={newBomRow.unit_price ?? 1.0}
                    onChange={(e) => setNewBomRow({ ...newBomRow, unit_price: Number(e.target.value) })}
                    placeholder="Unit Price"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-xs text-white"
                  />
                  <button
                    type="button"
                    onClick={handleAddBomRow}
                    className="rounded-lg border border-gold-500/40 bg-gold-500/15 px-3 py-1.5 text-xs font-semibold text-gold-300"
                  >
                    + Add BOM Row
                  </button>
                </div>
              </section>
            </div>
          )}

          {/* TAB 2: COST CALCULATOR & PRODUCTION PLANNING */}
          {tab === "cost" && selectedPlan && (
            <section className="panel-surface grid gap-5 rounded-2xl p-5 lg:grid-cols-12">
              <div className="space-y-3 text-xs lg:col-span-5">
                <h2 className="text-sm font-semibold text-white">10-Bucket Cost Calculator</h2>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-slate-400">Currency</label>
                    <select
                      value={calcCurrency}
                      onChange={(e) => setCalcCurrency(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-2 font-mono text-white"
                    >
                      {CURRENCIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Batch Quantity</label>
                    <input
                      type="number"
                      min={1}
                      value={calcQty}
                      onChange={(e) => setCalcQty(Math.max(1, Number(e.target.value)))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-2 font-mono text-white"
                    />
                  </div>
                </div>
                <div className="text-[11px] text-slate-400">Optional Manual Overrides (leave blank for automatic):</div>
                <div className="grid grid-cols-2 gap-2">
                  <input value={ovrPcb} onChange={(e) => setOvrPcb(e.target.value)} placeholder="PCB / unit" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                  <input value={ovrBattery} onChange={(e) => setOvrBattery(e.target.value)} placeholder="Battery / unit" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                  <input value={ovrEnclosure} onChange={(e) => setOvrEnclosure(e.target.value)} placeholder="Enclosure / unit" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                  <input value={ovrAssembly} onChange={(e) => setOvrAssembly(e.target.value)} placeholder="Assembly / unit" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                  <input value={ovrNre} onChange={(e) => setOvrNre(e.target.value)} placeholder="Tooling / NRE total" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                  <input value={ovrPackaging} onChange={(e) => setOvrPackaging(e.target.value)} placeholder="Packaging / unit" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                  <input value={ovrShipping} onChange={(e) => setOvrShipping(e.target.value)} placeholder="Shipping total" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                  <input value={ovrTesting} onChange={(e) => setOvrTesting(e.target.value)} placeholder="Testing total" className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-white" />
                </div>
                <button
                  type="button"
                  onClick={handleApplyCostCalc}
                  className="w-full rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2 font-semibold text-obsidian-950"
                >
                  Recalculate Production Cost
                </button>
              </div>

              <div className="space-y-4 lg:col-span-7">
                <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-4 text-xs">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-semibold text-white">Cost Breakdown ({String(cost.currency || selectedPlan.currency)})</span>
                    <span className="font-mono text-[11px] text-amber-300">{String(cost.fx_note || "")}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-3">
                    {[
                      ["Electronics", cost.electronics_cost],
                      ["Mechanical Parts", cost.mechanical_parts_cost],
                      ["PCB Fabrication", cost.pcb_cost],
                      ["Battery", cost.battery_cost],
                      ["Enclosure", cost.enclosure_cost],
                      ["Assembly", cost.assembly_cost],
                      ["Manufacturing NRE", cost.manufacturing_cost],
                      ["Packaging", cost.packaging_cost],
                      ["Shipping Estimate", cost.shipping_estimate],
                      ["Testing Cost", cost.testing_cost],
                    ].map(([label, val]) => (
                      <div key={String(label)} className="rounded-lg border border-slate-800 bg-obsidian-900 p-2">
                        <div className="text-[10px] text-slate-400">{String(label)}</div>
                        <div className="mt-0.5 text-slate-100">
                          {String(cost.currency_symbol || "$")}
                          {String(val ?? 0)}
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3 font-mono">
                    <div>
                      <span className="text-slate-400">Verified BOM / unit: </span>
                      <span className="text-emerald-300">
                        {String(cost.currency_symbol || "$")}
                        {String(cost.verified_bom_per_unit ?? 0)}
                      </span>
                      <span className="ml-3 text-slate-400">Unverified Est. / unit: </span>
                      <span className="text-amber-300">
                        {String(cost.currency_symbol || "$")}
                        {String(cost.unverified_estimated_bom_per_unit ?? 0)}
                      </span>
                    </div>
                    <div className="text-sm font-bold text-gold-300">
                      Total: {String(cost.currency_symbol || "$")}
                      {String(cost.total_estimated_cost ?? 0)}
                    </div>
                  </div>
                </div>

                {/* Production Planning Summary */}
                <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-4 text-xs">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-semibold text-white">Production Planning &amp; Lead Time</span>
                    <span className="font-mono text-[11px] text-electric-300">
                      Est. Lead Time: ~{String(prodPlan.estimated_lead_time_days || 7)} day(s)
                    </span>
                  </div>
                  <ul className="space-y-1 text-slate-300">
                    {((prodPlan.phases as string[]) || []).map((ph, i) => (
                      <li key={i} className="font-mono text-[11px]">
                        {ph}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </section>
          )}

          {/* TAB 3: MATERIALS & METHODS */}
          {tab === "materials" && (
            <div className="space-y-4">
              <section className="panel-surface rounded-2xl p-5">
                <h2 className="mb-3 text-sm font-semibold text-white">
                  Documented Material Comparison (11 Engineering Materials)
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                        <th className="py-2 pr-3">Material</th>
                        <th className="py-2 pr-3">Density (g/cm³)</th>
                        <th className="py-2 pr-3">Tensile (MPa)</th>
                        <th className="py-2 pr-3">HDT (°C)</th>
                        <th className="py-2 pr-3">Strengths &amp; Limitations</th>
                        <th className="py-2 pr-3">Source Reference</th>
                        {selectedPlan && <th className="py-2"></th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {(caps?.materials || []).map((mat) => (
                        <tr key={mat.id}>
                          <td className="py-2 pr-3">
                            <div className="font-semibold text-white">{mat.name}</div>
                            <div className="text-[10px] text-slate-400">{mat.category}</div>
                          </td>
                          <td className="py-2 pr-3 font-mono text-slate-200">{mat.density_g_cm3}</td>
                          <td className="py-2 pr-3 font-mono text-slate-200">{mat.tensile_strength_mpa}</td>
                          <td className="py-2 pr-3 font-mono text-slate-200">{mat.hdt_c}</td>
                          <td className="py-2 pr-3 text-[11px]">
                            <div className="text-emerald-300">+ {mat.pros}</div>
                            <div className="text-amber-300">- {mat.limitations}</div>
                          </td>
                          <td className="py-2 pr-3 text-[10px] text-slate-400">{mat.source_reference}</td>
                          {selectedPlan && (
                            <td className="py-2">
                              <button
                                type="button"
                                onClick={() => handleSelectMethodOrMaterial(undefined, mat.id)}
                                className={`rounded border px-2 py-1 text-[10px] ${
                                  selectedPlan.enclosure_material === mat.id
                                    ? "border-gold-400 bg-gold-500/20 text-gold-200"
                                    : "border-slate-700 text-slate-300 hover:border-electric-400"
                                }`}
                              >
                                {selectedPlan.enclosure_material === mat.id ? "Active" : "Select"}
                              </button>
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="panel-surface rounded-2xl p-5">
                <h2 className="mb-3 text-sm font-semibold text-white">Manufacturing Methods (When Appropriate &amp; Limitations)</h2>
                <div className="grid gap-3 md:grid-cols-2">
                  {(caps?.methods || []).map((m) => (
                    <div key={m.id} className="rounded-xl border border-slate-800 bg-obsidian-950 p-3.5 text-xs">
                      <div className="flex items-center justify-between">
                        <div className="font-semibold text-gold-300">{m.name}</div>
                        {selectedPlan && (
                          <button
                            type="button"
                            onClick={() => handleSelectMethodOrMaterial(m.id, undefined)}
                            className={`rounded border px-2 py-0.5 text-[10px] ${
                              selectedPlan.primary_method === m.id
                                ? "border-gold-400 bg-gold-500/20 text-gold-200"
                                : "border-slate-700 text-slate-300"
                            }`}
                          >
                            {selectedPlan.primary_method === m.id ? "Active Method" : "Use Method"}
                          </button>
                        )}
                      </div>
                      <div className="mt-1 font-mono text-[10px] text-slate-400">
                        Min Wall: {m.min_wall_mm} mm · Tol: ±{m.typical_tolerance_mm} mm · Ideal Batch: {m.ideal_qty_min}–{m.ideal_qty_max} · NRE: ${m.setup_nre_usd}
                      </div>
                      <div className="mt-2 text-[11px] text-emerald-300">Best for: {m.appropriate_when}</div>
                      <div className="mt-1 text-[11px] text-amber-300">Limits: {m.limitations}</div>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {/* TAB 4: DESIGN FOR MANUFACTURING */}
          {tab === "dfm" && selectedPlan && (
            <section className="panel-surface space-y-4 rounded-2xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-white">Design for Manufacturing (DFM) Inspection</h2>
                  <p className="text-xs text-slate-400">
                    Recommended process for {selectedPlan.production_quantity} units: {selectedPlan.dfm_report_json?.recommended_method}
                  </p>
                </div>
                <span
                  className={`rounded-lg border px-3 py-1 font-mono text-xs font-semibold ${
                    selectedPlan.dfm_report_json?.overall_status === "FAIL"
                      ? "border-rose-500/40 bg-rose-500/15 text-rose-300"
                      : selectedPlan.dfm_report_json?.overall_status === "PASS"
                      ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                      : "border-amber-500/40 bg-amber-500/15 text-amber-300"
                  }`}
                >
                  {selectedPlan.dfm_report_json?.overall_status || "PENDING"}
                </span>
              </div>
              <div className="grid gap-2.5 md:grid-cols-2">
                {(selectedPlan.dfm_report_json?.checks || []).map((chk, idx) => (
                  <div key={idx} className="rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-xs">
                    <div className="flex items-center justify-between font-mono text-[11px]">
                      <span className="font-semibold text-white">{chk.check}</span>
                      <span
                        className={`uppercase ${
                          chk.status === "fail"
                            ? "text-rose-400"
                            : chk.status === "warn"
                            ? "text-amber-300"
                            : chk.status === "pass"
                            ? "text-emerald-400"
                            : "text-electric-300"
                        }`}
                      >
                        {chk.status}
                      </span>
                    </div>
                    <div className="mt-1 text-slate-300">{chk.detail}</div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* TAB 5: 3D PRINTING WORKFLOW */}
          {tab === "print3d" && selectedPlan && (
            <section className="panel-surface grid gap-5 rounded-2xl p-5 lg:grid-cols-12">
              <div className="space-y-3 text-xs lg:col-span-5">
                <h2 className="text-sm font-semibold text-white">3D Printing &amp; Slicer Integration</h2>
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
                  <ShieldAlert className="mr-1 inline h-4 w-4" />
                  G-code is NEVER marked printer-validated unless CuraEngine / PrusaSlicer CLI actually sliced it.
                </div>
                <div>
                  <label className="mb-1 block text-slate-400">Printer Profile</label>
                  <select
                    value={printerProfile}
                    onChange={(e) => setPrinterProfile(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-2 text-white"
                  >
                    {Object.entries(caps?.printer_profiles || {}).map(([id, prof]) => (
                      <option key={id} value={id}>
                        {prof.name} ({prof.bed_mm.join("x")} mm)
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-slate-400">Material</label>
                    <select
                      value={printMaterial}
                      onChange={(e) => setPrintMaterial(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-white"
                    >
                      {(caps?.materials || []).map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Layer Height (mm)</label>
                    <input
                      type="number"
                      step="0.04"
                      min={0.05}
                      max={0.6}
                      value={layerHeight}
                      onChange={(e) => setLayerHeight(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Infill (%)</label>
                    <input
                      type="number"
                      min={5}
                      max={100}
                      value={infillPct}
                      onChange={(e) => setInfillPct(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                  <div className="flex items-end pb-1.5">
                    <label className="flex items-center gap-2 text-slate-200">
                      <input
                        type="checkbox"
                        checked={supportsEnabled}
                        onChange={(e) => setSupportsEnabled(e.target.checked)}
                      />
                      Generate Supports
                    </label>
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Nozzle Temp (°C)</label>
                    <input
                      type="number"
                      value={nozzleTemp}
                      onChange={(e) => setNozzleTemp(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Bed Temp (°C)</label>
                    <input
                      type="number"
                      value={bedTemp}
                      onChange={(e) => setBedTemp(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => handleRun3DPrint(false)}
                    className="rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-3.5 py-2 font-semibold text-obsidian-950"
                  >
                    Estimate Print &amp; Profile
                  </button>
                  <button
                    type="button"
                    onClick={() => handleRun3DPrint(true)}
                    className="rounded-xl border border-slate-700 bg-obsidian-950 px-3 py-2 text-slate-200"
                  >
                    Strict Slicer G-code
                  </button>
                </div>
                <div className="flex flex-wrap gap-2 pt-1">
                  {selectedPlan.cad_design_id && (
                    <button
                      type="button"
                      onClick={() => api.downloadCadExport(selectedPlan.cad_design_id!, "stl")}
                      className="inline-flex items-center gap-1 rounded-lg border border-electric-500/40 bg-electric-500/15 px-2.5 py-1 text-[11px] text-electric-200"
                    >
                      <Download className="h-3 w-3" /> Export STL Model
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => api.downloadManufacturingExport(selectedPlan.id, "print_profile_ini")}
                    className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300"
                  >
                    Download Slicer .ini
                  </button>
                  <button
                    type="button"
                    onClick={() => api.downloadManufacturingExport(selectedPlan.id, "preview_gcode")}
                    className="rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300"
                  >
                    Export Preview Header
                  </button>
                </div>
              </div>

              <div className="space-y-3 rounded-xl border border-slate-800 bg-obsidian-950 p-4 text-xs lg:col-span-7">
                <div className="grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-3">
                  <div className="rounded-lg border border-slate-800 bg-obsidian-900 p-2">
                    <div className="text-[10px] text-slate-400">Est. Print Time</div>
                    <div className="text-gold-300">{String(print3d.estimated_print_time_min ?? 0)} min</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-obsidian-900 p-2">
                    <div className="text-[10px] text-slate-400">Est. Mass / Filament</div>
                    <div className="text-electric-300">
                      {String(print3d.estimated_mass_g ?? 0)} g ({String(print3d.estimated_filament_m ?? 0)} m)
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-obsidian-900 p-2">
                    <div className="text-[10px] text-slate-400">Fits Printer Bed</div>
                    <div className={print3d.fits_printer_bed ? "text-emerald-300" : "text-rose-300"}>
                      {print3d.fits_printer_bed ? "YES" : "NO"} · {String(print3d.layer_count ?? 0)} layers
                    </div>
                  </div>
                </div>
                <div className="font-mono text-[11px] text-amber-300">
                  {String(print3d.honesty_note || "")}
                </div>
                <pre className="max-h-52 overflow-auto rounded-lg border border-slate-800 bg-black/50 p-3 font-mono text-[11px] text-slate-300">
                  {String(print3d.preview_gcode || "; Run Estimate Print to generate slicer preview")}
                </pre>
              </div>
            </section>
          )}

          {/* TAB 6: SUPPLIERS & PROCUREMENT */}
          {tab === "suppliers" && (
            <section className="panel-surface grid gap-5 rounded-2xl p-5 lg:grid-cols-12">
              <div className="space-y-3 text-xs lg:col-span-5">
                <h2 className="text-sm font-semibold text-white">Add / Verify Supplier Quote</h2>
                <input
                  value={supForm.supplier_name}
                  onChange={(e) => setSupForm({ ...supForm, supplier_name: e.target.value })}
                  placeholder="Supplier Name (e.g. DigiKey)"
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-white"
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    value={supForm.product_name}
                    onChange={(e) => setSupForm({ ...supForm, product_name: e.target.value })}
                    placeholder="Product Name"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-white"
                  />
                  <input
                    value={supForm.manufacturer_part_number}
                    onChange={(e) => setSupForm({ ...supForm, manufacturer_part_number: e.target.value })}
                    placeholder="MPN (e.g. ESP32-WROOM-32E)"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                  />
                  <input
                    value={supForm.manufacturer}
                    onChange={(e) => setSupForm({ ...supForm, manufacturer: e.target.value })}
                    placeholder="Manufacturer"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-white"
                  />
                  <input
                    value={supForm.unit_price}
                    onChange={(e) => setSupForm({ ...supForm, unit_price: e.target.value })}
                    placeholder="Unit Price"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                  />
                  <input
                    type="number"
                    min={1}
                    value={supForm.moq}
                    onChange={(e) => setSupForm({ ...supForm, moq: Number(e.target.value) })}
                    placeholder="MOQ"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                  />
                  <input
                    type="number"
                    min={0}
                    value={supForm.lead_time_days}
                    onChange={(e) => setSupForm({ ...supForm, lead_time_days: Number(e.target.value) })}
                    placeholder="Lead Time (days)"
                    className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                  />
                </div>
                <input
                  value={supForm.product_url}
                  onChange={(e) => setSupForm({ ...supForm, product_url: e.target.value })}
                  placeholder="Distributor Product URL"
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-white"
                />
                <label className="flex items-center gap-2 text-slate-200">
                  <input
                    type="checkbox"
                    checked={supForm.price_verified}
                    onChange={(e) => setSupForm({ ...supForm, price_verified: e.target.checked })}
                  />
                  Mark as Verified Distributor Quote (timestamps Last Verified Date)
                </label>
                <button
                  type="button"
                  onClick={async () => {
                    setErrorMsg(null);
                    try {
                      await api.createSupplierItem({
                        ...supForm,
                        unit_price: supForm.unit_price.trim() ? Number(supForm.unit_price) : null,
                      });
                      await refreshSuppliers();
                      setStatusMsg("Supplier quote saved to catalog.");
                    } catch (err) {
                      setErrorMsg(err instanceof Error ? err.message : "Failed to add supplier.");
                    }
                  }}
                  className="w-full rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-2 font-semibold text-obsidian-950"
                >
                  Save Supplier Record
                </button>
              </div>

              <div className="space-y-3 lg:col-span-7">
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={supSearch}
                    onChange={(e) => setSupSearch(e.target.value)}
                    placeholder="Search supplier, product, or MPN..."
                    className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-xs text-white"
                  />
                  <label className="flex items-center gap-1.5 text-xs text-slate-300">
                    <input
                      type="checkbox"
                      checked={supVerifiedOnly}
                      onChange={(e) => {
                        setSupVerifiedOnly(e.target.checked);
                        refreshSuppliers(supSearch, e.target.checked);
                      }}
                    />
                    Verified only
                  </label>
                  <button
                    type="button"
                    onClick={() => refreshSuppliers()}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200"
                  >
                    Search
                  </button>
                </div>

                <div className="max-h-96 space-y-2 overflow-y-auto">
                  {suppliers.map((s) => (
                    <div key={s.id} className="rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="font-semibold text-white">{s.product_name}</span>
                          <span className="ml-2 font-mono text-[11px] text-electric-300">{s.manufacturer_part_number}</span>
                        </div>
                        <span
                          className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-[10px] ${
                            s.price_verified
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-amber-500/15 text-amber-300"
                          }`}
                        >
                          {s.price_verified ? <ShieldCheck className="h-3 w-3" /> : <Boxes className="h-3 w-3" />}
                          {s.price_verified ? `VERIFIED · ${s.unit_price} ${s.currency}` : "UNVERIFIED REFERENCE"}
                        </span>
                      </div>
                      <div className="mt-1 text-[11px] text-slate-400">
                        {s.supplier_name} · MOQ: {s.moq} · Lead: {s.lead_time_days ?? "?"}d · Status: {s.availability_status}
                        {s.last_verified_at && ` · Verified: ${s.last_verified_at.slice(0, 10)}`}
                      </div>
                      {!s.is_curated_reference && (
                        <div className="mt-2 flex gap-2">
                          <button
                            type="button"
                            onClick={async () => {
                              await api.deleteSupplierItem(s.id);
                              await refreshSuppliers();
                            }}
                            className="text-[10px] text-rose-400 hover:underline"
                          >
                            Delete Quote
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </section>
          )}

          {/* TAB 7: DOCUMENTATION & EXPORTS */}
          {tab === "docs" && selectedPlan && (
            <section className="panel-surface space-y-4 rounded-2xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <PackageCheck className="h-4 w-4 text-gold-300" />
                  Production Documentation Package
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => api.downloadManufacturingExport(selectedPlan.id, "documentation_md")}
                    className="inline-flex items-center gap-1 rounded-lg bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-1.5 text-xs font-semibold text-obsidian-950"
                  >
                    <Download className="h-3.5 w-3.5" /> Download Markdown
                  </button>
                  <button
                    type="button"
                    onClick={() => api.downloadManufacturingExport(selectedPlan.id, "bom_csv")}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200"
                  >
                    Download BOM CSV
                  </button>
                  <button
                    type="button"
                    onClick={() => api.downloadManufacturingExport(selectedPlan.id, "plan_json")}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200"
                  >
                    Download JSON
                  </button>
                  {activeProject && (
                    <button
                      type="button"
                      onClick={async () => {
                        const pf = await api.saveManufacturingExportToProject(selectedPlan.id, "documentation_md");
                        setStatusMsg(`Saved '${pf.original_filename}' to Project Vault.`);
                        await onUpdated?.();
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/10 px-3 py-1.5 text-xs text-gold-300"
                    >
                      <FolderPlus className="h-3.5 w-3.5" /> Save to Vault
                    </button>
                  )}
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-4">
                <MarkdownRenderer content={String(docs.markdown || "")} />
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
};
