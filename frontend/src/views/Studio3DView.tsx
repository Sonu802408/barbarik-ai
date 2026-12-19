import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import {
  Environment,
  GizmoHelper,
  GizmoViewport,
  Grid,
  Line,
  OrbitControls,
  OrthographicCamera,
  PerspectiveCamera,
  TransformControls,
} from "@react-three/drei";
import * as THREE from "three";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { OBJLoader } from "three/examples/jsm/loaders/OBJLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import {
  Box,
  Camera,
  Copy,
  Download,
  Eye,
  EyeOff,
  History,
  Layers,
  Loader2,
  Move,
  Plus,
  Redo2,
  RotateCw,
  Ruler,
  Save,
  Scale,
  Sparkles,
  Trash2,
  Undo2,
  Upload,
} from "lucide-react";
import { CadPartNode } from "../components/CadPartMesh";
import { api, ApiError } from "../lib/api";
import type {
  AIProviderStatus,
  CadCapabilities,
  CadDesign,
  CadPart,
  CadScene,
  CadVersion,
  ProjectDetail,
} from "../types";

interface Studio3DViewProps {
  activeProject: ProjectDetail | null;
  aiStatus?: AIProviderStatus | null;
  onDesignChanged?: () => Promise<void>;
}

type InspectorTab = "params" | "assembly" | "generate" | "analysis";
type TransformMode = "translate" | "rotate" | "scale";

const COMPONENT_CATALOG: Array<{ type: string; label: string; defaultLayer: string }> = [
  { type: "enclosure", label: "Enclosure", defaultLayer: "enclosure" },
  { type: "mounting_plate", label: "Mounting Plate", defaultLayer: "enclosure" },
  { type: "pcb_board", label: "PCB Board", defaultLayer: "electronics" },
  { type: "battery_compartment", label: "Battery Bay", defaultLayer: "electronics" },
  { type: "button", label: "Button", defaultLayer: "enclosure" },
  { type: "connector", label: "Connector", defaultLayer: "electronics" },
  { type: "sensor_mount", label: "Sensor / Cam Mount", defaultLayer: "enclosure" },
  { type: "ventilation", label: "Vent Grille", defaultLayer: "enclosure" },
  { type: "bracket", label: "Bracket", defaultLayer: "enclosure" },
  { type: "hinge", label: "Hinge", defaultLayer: "enclosure" },
  { type: "gear", label: "Spur Gear", defaultLayer: "fasteners" },
  { type: "shaft", label: "Shaft", defaultLayer: "fasteners" },
  { type: "bearing", label: "Bearing", defaultLayer: "fasteners" },
  { type: "screw", label: "Screw", defaultLayer: "fasteners" },
  { type: "bolt", label: "Hex Bolt", defaultLayer: "fasteners" },
  { type: "nut", label: "Hex Nut", defaultLayer: "fasteners" },
  { type: "box", label: "Box Primitive", defaultLayer: "enclosure" },
  { type: "cylinder", label: "Cylinder", defaultLayer: "enclosure" },
  { type: "sphere", label: "Sphere", defaultLayer: "enclosure" },
];

const DEFAULT_PART_PARAMS: Record<string, Record<string, unknown>> = {
  enclosure: { length: 84, width: 54, height: 24, wall_thickness: 2.4, mounting_points: 4 },
  screw: { length: 12, diameter: 4, thickness: 2.4 },
  bolt: { length: 16, diameter: 6, thickness: 3.5 },
  nut: { diameter: 7, bore_diameter: 3.2, thickness: 2.8 },
  bracket: { length: 24, width: 18, height: 22, thickness: 2.5 },
  hinge: { length: 28, width: 20, diameter: 5, thickness: 2.2 },
  gear: { diameter: 28, teeth: 18, bore_diameter: 6, thickness: 5 },
  shaft: { length: 36, diameter: 6, thickness: 4 },
  bearing: { diameter: 22, bore_diameter: 8, thickness: 7 },
  mounting_plate: { length: 64, width: 44, thickness: 2.5, height: 2.5 },
  pcb_board: { length: 72, width: 44, thickness: 1.6, height: 1.6 },
  button: { diameter: 9, height: 5, thickness: 1.6 },
  connector: { length: 10, width: 8, height: 4 },
  ventilation: { length: 36, width: 16, thickness: 2, vent_slots: 6 },
  battery_compartment: { length: 52, width: 32, height: 10, wall_thickness: 1.8 },
  sensor_mount: { diameter: 18, bore_diameter: 10, height: 8, length: 34, width: 20, thickness: 2 },
  box: { length: 24, width: 24, height: 24 },
  cylinder: { diameter: 18, height: 26 },
  sphere: { diameter: 20 },
};

const BG_PRESETS: Record<string, string> = {
  obsidian: "#06090f",
  blueprint: "#091c3a",
  studio: "#181a20",
  daylight: "#d9e2ec",
};

const makeInitialScene = (): CadScene => ({
  layers: [
    { id: "enclosure", name: "Enclosure", visible: true, locked: false },
    { id: "electronics", name: "Electronics", visible: true, locked: false },
    { id: "fasteners", name: "Fasteners & Hardware", visible: true, locked: false },
  ],
  camera: { mode: "perspective", position: [140, 95, 140], target: [0, 0, 0] },
  render_settings: {
    background_preset: "obsidian",
    environment_lighting: "studio",
    shadows: true,
    wireframe: false,
  },
  parts: [
    {
      id: "part-enclosure-1",
      name: "Primary Enclosure Shell",
      component_type: "enclosure",
      parent_id: null,
      layer: "enclosure",
      visible: true,
      transform: { position: [0, 0, 0], rotation: [0, 0, 0], scale: [1, 1, 1] },
      params: { ...DEFAULT_PART_PARAMS.enclosure },
      tolerance_mm: 0.2,
      material_id: "abs_plastic",
      color: "#1e293b",
      metalness: 0.15,
      roughness: 0.45,
      joint: { type: "fixed", axis: "y", min_limit: 0, max_limit: 0, current_value: 0 },
    },
    {
      id: "part-pcb-1",
      name: "Main Control PCB",
      component_type: "pcb_board",
      parent_id: "part-enclosure-1",
      layer: "electronics",
      visible: true,
      transform: { position: [0, -4, 0], rotation: [0, 0, 0], scale: [1, 1, 1] },
      params: { ...DEFAULT_PART_PARAMS.pcb_board },
      tolerance_mm: 0.15,
      material_id: "fr4_pcb",
      color: "#065f46",
      metalness: 0.25,
      roughness: 0.45,
      joint: { type: "fixed", axis: "y", min_limit: 0, max_limit: 0, current_value: 0 },
    },
  ],
});

const TurntableGroup: React.FC<{ autoRotate: boolean; children: React.ReactNode }> = ({
  autoRotate,
  children,
}) => {
  const ref = useRef<THREE.Group>(null);
  useFrame((_, delta) => {
    if (autoRotate && ref.current) {
      ref.current.rotation.y += delta * 0.4;
    }
  });
  return <group ref={ref}>{children}</group>;
};

const ViewportHelpers: React.FC<{
  cameraPresetTrigger: { key: number; pos: [number, number, number] } | null;
  screenshotTrigger: number;
  designName: string;
}> = ({ cameraPresetTrigger, screenshotTrigger, designName }) => {
  const { camera, gl, scene } = useThree();

  useEffect(() => {
    if (cameraPresetTrigger) {
      camera.position.set(...cameraPresetTrigger.pos);
      camera.lookAt(0, 0, 0);
      camera.updateProjectionMatrix();
    }
  }, [cameraPresetTrigger, camera]);

  useEffect(() => {
    if (screenshotTrigger > 0) {
      gl.render(scene, camera);
      const url = gl.domElement.toDataURL("image/png");
      const a = document.createElement("a");
      a.href = url;
      a.download = `${designName.replace(/\s+/g, "_")}_render.png`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
  }, [screenshotTrigger, gl, scene, camera, designName]);

  return null;
};

export const Studio3DView: React.FC<Studio3DViewProps> = ({
  activeProject,
  aiStatus,
  onDesignChanged,
}) => {
  const [capabilities, setCapabilities] = useState<CadCapabilities | null>(null);
  const [designs, setDesigns] = useState<CadDesign[]>([]);
  const [activeDesign, setActiveDesign] = useState<CadDesign | null>(null);
  const [versions, setVersions] = useState<CadVersion[]>([]);
  const [scene, setScene] = useState<CadScene>(makeInitialScene);
  const [undoStack, setUndoStack] = useState<CadScene[]>([]);
  const [redoStack, setRedoStack] = useState<CadScene[]>([]);

  const [selectedPartId, setSelectedPartId] = useState<string | null>("part-enclosure-1");
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("params");
  const [cameraMode, setCameraMode] = useState<"perspective" | "orthographic">("perspective");
  const [transformMode, setTransformMode] = useState<TransformMode>("translate");
  const [autoRotate, setAutoRotate] = useState(false);
  const [explodeFactor, setExplodeFactor] = useState(0);
  const [shadows, setShadows] = useState(true);
  const [wireframe, setWireframe] = useState(false);
  const [bgPreset, setBgPreset] = useState<string>("obsidian");
  const [cameraPresetTrigger, setCameraPresetTrigger] = useState<{
    key: number;
    pos: [number, number, number];
  } | null>(null);
  const [screenshotTrigger, setScreenshotTrigger] = useState(0);

  // Measurement Tool
  const [measureMode, setMeasureMode] = useState(false);
  const [measurePts, setMeasurePts] = useState<Array<[number, number, number]>>([]);

  // Imported Reference Mesh Overlay
  const [refMesh, setRefMesh] = useState<THREE.Object3D | null>(null);
  const [refMeshName, setRefMeshName] = useState<string>("");

  // Generation / Export / Save State
  const [genMode, setGenMode] = useState("parametric");
  const [genPrompt, setGenPrompt] = useState("");
  const [genSketch, setGenSketch] = useState<{ base64: string; mime: string; name: string } | null>(null);
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [exportFormat, setExportFormat] = useState("stl");
  const [exporting, setExporting] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [designNameInput, setDesignNameInput] = useState("Gadget CAD Assembly");

  const partRefs = useRef<Record<string, THREE.Group | null>>({});

  const commitSceneChange = useCallback(
    (updater: (prev: CadScene) => CadScene) => {
      setScene((prev) => {
        setUndoStack((u) => [...u.slice(-24), prev]);
        setRedoStack([]);
        return updater(prev);
      });
    },
    []
  );

  const handleUndo = () => {
    setUndoStack((u) => {
      if (u.length === 0) return u;
      const previous = u[u.length - 1];
      setRedoStack((r) => [...r, scene]);
      setScene(previous);
      return u.slice(0, -1);
    });
  };

  const handleRedo = () => {
    setRedoStack((r) => {
      if (r.length === 0) return r;
      const next = r[r.length - 1];
      setUndoStack((u) => [...u, scene]);
      setScene(next);
      return r.slice(0, -1);
    });
  };

  const loadDesignsAndCaps = useCallback(async () => {
    try {
      const [caps, list] = await Promise.all([
        api.getCadCapabilities(),
        api.listCadDesigns(activeProject?.id),
      ]);
      setCapabilities(caps);
      setDesigns(list.items);
      if (list.items.length > 0) {
        const current = list.items[0];
        setActiveDesign(current);
        setDesignNameInput(current.name);
        setScene(current.scene_json);
        setSelectedPartId(current.scene_json.parts?.[0]?.id || null);
        const vers = await api.listCadVersions(current.id);
        setVersions(vers);
      } else {
        setActiveDesign(null);
        setVersions([]);
        setScene(makeInitialScene());
        setDesignNameInput(activeProject ? `${activeProject.name} Enclosure` : "Gadget CAD Assembly");
      }
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to load CAD Studio.");
    }
  }, [activeProject?.id, activeProject?.name]);

  useEffect(() => {
    loadDesignsAndCaps();
  }, [loadDesignsAndCaps]);

  const selectDesign = async (design: CadDesign) => {
    setActiveDesign(design);
    setDesignNameInput(design.name);
    setScene(design.scene_json);
    setUndoStack([]);
    setRedoStack([]);
    setSelectedPartId(design.scene_json.parts?.[0]?.id || null);
    try {
      setVersions(await api.listCadVersions(design.id));
    } catch {
      setVersions([]);
    }
  };

  const handleSaveDesign = async (createSnapshot = false) => {
    setSaving(true);
    setErrorBanner(null);
    setNotice(null);
    try {
      let saved: CadDesign;
      if (activeDesign) {
        saved = await api.updateCadDesign(activeDesign.id, {
          name: designNameInput.trim() || activeDesign.name,
          scene_json: scene,
          create_version_snapshot: createSnapshot,
          commit_note: createSnapshot ? `Manual snapshot v${activeDesign.version + 1}` : "Saved workspace",
        });
      } else {
        saved = await api.createCadDesign({
          name: designNameInput.trim() || "Gadget CAD Assembly",
          project_id: activeProject?.id,
          scene_json: scene,
        });
      }
      setActiveDesign(saved);
      setDesigns((prev) => {
        const exists = prev.some((d) => d.id === saved.id);
        return exists ? prev.map((d) => (d.id === saved.id ? saved : d)) : [saved, ...prev];
      });
      setVersions(await api.listCadVersions(saved.id));
      setNotice(createSnapshot ? `Saved version v${saved.version}.` : `Saved "${saved.name}".`);
      if (onDesignChanged) await onDesignChanged();
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to save 3D design.");
    } finally {
      setSaving(false);
    }
  };

  const handleDuplicate = async () => {
    if (!activeDesign) return;
    try {
      const dup = await api.duplicateCadDesign(activeDesign.id, {
        name: `${activeDesign.name} Copy`,
        project_id: activeProject?.id,
      });
      setDesigns((prev) => [dup, ...prev]);
      await selectDesign(dup);
      setNotice(`Duplicated design as "${dup.name}".`);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Duplicate failed.");
    }
  };

  const handleRestoreVersion = async (versionId: string) => {
    if (!activeDesign) return;
    try {
      const restored = await api.restoreCadVersion(activeDesign.id, versionId);
      setActiveDesign(restored);
      setScene(restored.scene_json);
      setVersions(await api.listCadVersions(restored.id));
      setNotice(`Restored snapshot into v${restored.version}.`);
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Restore failed.");
    }
  };

  const handleAddComponent = (type: string, label: string, defaultLayer: string) => {
    const newId = `part-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
    const newPart: CadPart = {
      id: newId,
      name: `${label} ${scene.parts.length + 1}`,
      component_type: type,
      parent_id: selectedPartId && type !== "enclosure" ? selectedPartId : null,
      layer: defaultLayer,
      visible: true,
      transform: {
        position: [scene.parts.length * 8, 8, 0],
        rotation: [0, 0, 0],
        scale: [1, 1, 1],
      },
      params: { ...(DEFAULT_PART_PARAMS[type] || { length: 20, width: 20, height: 20 }) },
      tolerance_mm: 0.2,
      material_id: type === "pcb_board" ? "fr4_pcb" : defaultLayer === "fasteners" ? "stainless_304" : "abs_plastic",
      color: type === "pcb_board" ? "#065f46" : defaultLayer === "fasteners" ? "#cbd5e1" : "#334155",
      metalness: defaultLayer === "fasteners" ? 0.88 : 0.2,
      roughness: defaultLayer === "fasteners" ? 0.25 : 0.5,
      joint: { type: "fixed", axis: "y", min_limit: -90, max_limit: 90, current_value: 0 },
    };
    commitSceneChange((prev) => ({ ...prev, parts: [...prev.parts, newPart] }));
    setSelectedPartId(newId);
  };

  const selectedPart = useMemo(
    () => scene.parts.find((p) => p.id === selectedPartId) || null,
    [scene.parts, selectedPartId]
  );

  const updateSelectedPart = (updater: (p: CadPart) => CadPart) => {
    if (!selectedPartId) return;
    commitSceneChange((prev) => ({
      ...prev,
      parts: prev.parts.map((p) => (p.id === selectedPartId ? updater(p) : p)),
    }));
  };

  const handleDeleteSelectedPart = () => {
    if (!selectedPartId) return;
    commitSceneChange((prev) => ({
      ...prev,
      parts: prev.parts
        .filter((p) => p.id !== selectedPartId)
        .map((p) => (p.parent_id === selectedPartId ? { ...p, parent_id: null } : p)),
    }));
    setSelectedPartId(null);
  };

  const handleRunAnalysis = async () => {
    setAnalyzing(true);
    setErrorBanner(null);
    try {
      let design = activeDesign;
      if (!design) {
        design = await api.createCadDesign({
          name: designNameInput.trim() || "Gadget CAD Assembly",
          project_id: activeProject?.id,
          scene_json: scene,
        });
      } else {
        design = await api.updateCadDesign(design.id, { scene_json: scene });
      }
      const analyzed = await api.analyzeCadDesign(design.id);
      setActiveDesign(analyzed);
      setDesigns((prev) => {
        const exists = prev.some((d) => d.id === analyzed.id);
        return exists ? prev.map((d) => (d.id === analyzed.id ? analyzed : d)) : [analyzed, ...prev];
      });
      setInspectorTab("analysis");
      setNotice("Updated approximate dimensional, mass, and clearance analysis.");
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleExport = async (saveToVault: boolean) => {
    if (!activeDesign) {
      setErrorBanner("Save the design first before exporting.");
      return;
    }
    setExporting(true);
    setErrorBanner(null);
    setNotice(null);
    try {
      if (saveToVault) {
        const fileItem = await api.saveCadExportToProject(activeDesign.id, exportFormat, explodeFactor);
        setNotice(`Saved export '${fileItem.original_filename}' to Project Artifact Vault.`);
        if (onDesignChanged) await onDesignChanged();
      } else {
        await api.downloadCadExport(activeDesign.id, exportFormat, explodeFactor);
        setNotice(`Downloaded ${exportFormat.toUpperCase()} export.`);
      }
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Export failed.");
    } finally {
      setExporting(false);
    }
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (genPrompt.trim().length < 3 || generating) return;
    setGenerating(true);
    setErrorBanner(null);
    setNotice(null);
    try {
      const created = await api.generateCadDesign({
        mode: genMode,
        prompt: genPrompt.trim(),
        project_id: activeProject?.id,
        base_design_id: genMode === "modify_existing" ? activeDesign?.id : undefined,
        image_base64: genSketch?.base64,
        image_mime_type: genSketch?.mime,
      });
      setDesigns((prev) => {
        const exists = prev.some((d) => d.id === created.id);
        return exists ? prev.map((d) => (d.id === created.id ? created : d)) : [created, ...prev];
      });
      await selectDesign(created);
      setNotice(`Generated "${created.name}" (${String(created.generation_meta_json?.method || genMode)}).`);
      if (onDesignChanged) await onDesignChanged();
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "3D generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  const handleUploadReferenceModel = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorBanner(null);
    const ext = file.name.split(".").pop()?.toLowerCase();
    try {
      const buf = await file.arrayBuffer();
      if (ext === "stl") {
        const geo = new STLLoader().parse(buf);
        geo.center();
        const mesh = new THREE.Mesh(
          geo,
          new THREE.MeshStandardMaterial({ color: "#38bdf8", metalness: 0.3, roughness: 0.45, transparent: true, opacity: 0.75 })
        );
        setRefMesh(mesh);
      } else if (ext === "obj") {
        const text = new TextDecoder().decode(buf);
        const grp = new OBJLoader().parse(text);
        setRefMesh(grp);
      } else if (ext === "glb" || ext === "gltf") {
        const gltf = await new GLTFLoader().parseAsync(buf, "");
        setRefMesh(gltf.scene);
      } else {
        setErrorBanner("Preview supports .stl, .obj, .glb, or .gltf reference files.");
        return;
      }
      setRefMeshName(file.name);
      if (activeProject) {
        await api.uploadProjectFile(activeProject.id, file);
        if (onDesignChanged) await onDesignChanged();
      }
      setNotice(`Loaded reference model "${file.name}" into viewport.`);
    } catch {
      setErrorBanner(`Failed to parse reference model "${file.name}".`);
    } finally {
      e.target.value = "";
    }
  };

  const hiddenLayers = useMemo(
    () => new Set(scene.layers.filter((l) => !l.visible).map((l) => l.id)),
    [scene.layers]
  );

  const measureDistance = useMemo(() => {
    if (measurePts.length !== 2) return null;
    const [a, b] = measurePts;
    return Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
  }, [measurePts]);

  const rootParts = scene.parts.filter((p) => !p.parent_id || !scene.parts.some((x) => x.id === p.parent_id));
  const selectedObj3D =
    selectedPart && selectedPartId && partRefs.current[selectedPartId]?.parent
      ? partRefs.current[selectedPartId] || undefined
      : undefined;

  return (
    <div className="mx-auto flex h-full max-w-[1600px] flex-col space-y-3">
      {/* Top Studio Toolbar */}
      <div className="panel-surface flex flex-wrap items-center justify-between gap-2 rounded-2xl p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-electric-500/30 bg-electric-500/10 text-electric-300">
            <Box className="h-5 w-5" />
          </div>
          <input
            type="text"
            value={designNameInput}
            onChange={(e) => setDesignNameInput(e.target.value)}
            className="w-44 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs font-semibold text-white focus:border-electric-500 focus:outline-none"
          />
          {designs.length > 0 && (
            <select
              value={activeDesign?.id || ""}
              onChange={(e) => {
                const found = designs.find((d) => d.id === e.target.value);
                if (found) selectDesign(found);
              }}
              className="max-w-[170px] rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-xs text-slate-200"
            >
              {designs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} (v{d.version})
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => {
              setActiveDesign(null);
              setVersions([]);
              setScene(makeInitialScene());
              setDesignNameInput("New CAD Assembly");
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
          >
            <Plus className="h-3.5 w-3.5" />
            New
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSaveDesign(false)}
            className="inline-flex items-center gap-1 rounded-lg bg-electric-500 px-3 py-1.5 text-xs font-semibold text-obsidian-950 hover:bg-electric-400 disabled:opacity-50"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            Save
          </button>
          {activeDesign && (
            <>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSaveDesign(true)}
                title="Create new version snapshot"
                className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1.5 text-xs font-medium text-gold-300 hover:bg-gold-500/20"
              >
                <History className="h-3.5 w-3.5" />
                +Version
              </button>
              <button
                type="button"
                onClick={handleDuplicate}
                title="Duplicate design"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
              >
                <Copy className="h-3.5 w-3.5" />
                Duplicate
              </button>
            </>
          )}
        </div>

        {/* Viewport Controls */}
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={undoStack.length === 0}
            onClick={handleUndo}
            title="Undo"
            className="rounded-lg border border-slate-800 bg-obsidian-950 p-1.5 text-slate-300 hover:text-white disabled:opacity-40"
          >
            <Undo2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={redoStack.length === 0}
            onClick={handleRedo}
            title="Redo"
            className="rounded-lg border border-slate-800 bg-obsidian-950 p-1.5 text-slate-300 hover:text-white disabled:opacity-40"
          >
            <Redo2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setTransformMode("translate")}
            title="Move"
            className={`rounded-lg border p-1.5 ${transformMode === "translate" ? "border-electric-500 bg-electric-500/15 text-electric-300" : "border-slate-800 text-slate-400"}`}
          >
            <Move className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setTransformMode("rotate")}
            title="Rotate"
            className={`rounded-lg border p-1.5 ${transformMode === "rotate" ? "border-electric-500 bg-electric-500/15 text-electric-300" : "border-slate-800 text-slate-400"}`}
          >
            <RotateCw className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setTransformMode("scale")}
            title="Scale"
            className={`rounded-lg border p-1.5 ${transformMode === "scale" ? "border-electric-500 bg-electric-500/15 text-electric-300" : "border-slate-800 text-slate-400"}`}
          >
            <Scale className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setCameraMode((m) => (m === "perspective" ? "orthographic" : "perspective"))}
            className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1 font-mono text-[10px] text-slate-200"
          >
            {cameraMode === "perspective" ? "Persp" : "Ortho"}
          </button>
          <button
            type="button"
            onClick={() => {
              setMeasureMode((m) => !m);
              setMeasurePts([]);
            }}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] ${
              measureMode ? "border-gold-500 bg-gold-500/15 text-gold-300" : "border-slate-800 text-slate-300"
            }`}
          >
            <Ruler className="h-3.5 w-3.5" />
            Measure
          </button>
          <button
            type="button"
            onClick={() => setAutoRotate((a) => !a)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] ${
              autoRotate ? "border-gold-500 bg-gold-500/15 text-gold-300" : "border-slate-800 text-slate-300"
            }`}
          >
            360°
          </button>
          <button
            type="button"
            onClick={() => setWireframe((w) => !w)}
            className={`rounded-lg border px-2 py-1 text-[11px] ${
              wireframe ? "border-electric-500 bg-electric-500/15 text-electric-300" : "border-slate-800 text-slate-300"
            }`}
          >
            Wire
          </button>
          <button
            type="button"
            onClick={() => setScreenshotTrigger((s) => s + 1)}
            title="Capture Screenshot"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1 text-[11px] text-slate-300 hover:text-white"
          >
            <Camera className="h-3.5 w-3.5" />
          </button>
          <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1 text-[11px] text-slate-300 hover:text-white">
            <Upload className="h-3.5 w-3.5" />
            Ref 3D
            <input
              type="file"
              accept=".stl,.obj,.glb,.gltf"
              onChange={handleUploadReferenceModel}
              className="hidden"
            />
          </label>
        </div>
      </div>

      {errorBanner && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
          {errorBanner}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
          {notice}
        </div>
      )}

      {/* Main 3-Column CAD Studio Layout */}
      <div className="grid flex-1 gap-3 lg:grid-cols-12 min-h-[540px]">
        {/* Left: Component Palette, Assembly Tree & Layers */}
        <div className="panel-surface flex flex-col space-y-3 rounded-2xl p-3 lg:col-span-3 overflow-y-auto max-h-[680px]">
          <div>
            <h2 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-gold-300">
              Mechanical Components
            </h2>
            <div className="grid grid-cols-2 gap-1">
              {COMPONENT_CATALOG.map((item) => (
                <button
                  key={item.type}
                  type="button"
                  onClick={() => handleAddComponent(item.type, item.label, item.defaultLayer)}
                  className="truncate rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1 text-left text-[10px] text-slate-300 hover:border-electric-500/40 hover:text-electric-300"
                >
                  + {item.label}
                </button>
              ))}
            </div>
          </div>

          <div className="border-t border-slate-800 pt-2">
            <h2 className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-electric-300">
              <Layers className="h-3.5 w-3.5" />
              Layers & Visibility
            </h2>
            <div className="space-y-1">
              {scene.layers.map((layer) => (
                <div key={layer.id} className="flex items-center justify-between rounded-lg bg-obsidian-950/70 px-2 py-1 text-[11px]">
                  <span className="text-slate-300">{layer.name}</span>
                  <button
                    type="button"
                    onClick={() =>
                      commitSceneChange((prev) => ({
                        ...prev,
                        layers: prev.layers.map((l) => (l.id === layer.id ? { ...l, visible: !l.visible } : l)),
                      }))
                    }
                    className="text-slate-400 hover:text-white"
                  >
                    {layer.visible ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5 text-rose-400" />}
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="border-t border-slate-800 pt-2 flex-1">
            <div className="mb-1.5 flex items-center justify-between">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                Assembly Tree ({scene.parts.length})
              </h2>
              <span className="font-mono text-[10px] text-slate-500">Explode: {explodeFactor.toFixed(1)}</span>
            </div>
            <input
              type="range"
              min={0}
              max={2}
              step={0.1}
              value={explodeFactor}
              onChange={(e) => setExplodeFactor(Number(e.target.value))}
              className="mb-2 w-full accent-gold-400"
            />
            <div className="space-y-1">
              {scene.parts.map((part) => {
                const isChild = Boolean(part.parent_id);
                const selected = part.id === selectedPartId;
                return (
                  <div
                    key={part.id}
                    className={`flex items-center justify-between rounded-lg border px-2 py-1 text-[11px] ${
                      isChild ? "ml-3" : ""
                    } ${
                      selected
                        ? "border-electric-500/50 bg-electric-500/15 text-white"
                        : "border-slate-800/70 bg-obsidian-950/60 text-slate-300"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedPartId(part.id)}
                      className="min-w-0 flex-1 truncate text-left"
                    >
                      {part.name}
                      {part.joint?.type && part.joint.type !== "fixed" && (
                        <span className="ml-1 font-mono text-[9px] text-gold-300">[{part.joint.type}]</span>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        commitSceneChange((prev) => ({
                          ...prev,
                          parts: prev.parts.map((p) => (p.id === part.id ? { ...p, visible: !p.visible } : p)),
                        }))
                      }
                      className="ml-1 text-slate-400 hover:text-white"
                    >
                      {part.visible ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3 text-rose-400" />}
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Center: 3D Three.js / R3F Viewport */}
        <div className="panel-surface relative flex flex-col overflow-hidden rounded-2xl lg:col-span-5 min-h-[460px]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 bg-obsidian-950/70 px-3 py-1.5 text-[10px]">
            <div className="flex gap-1">
              {(
                [
                  ["Iso", [140, 95, 140]],
                  ["Top", [0, 180, 0.1]],
                  ["Front", [0, 15, 180]],
                  ["Right", [180, 15, 0]],
                ] as Array<[string, [number, number, number]]>
              ).map(([lbl, pos]) => (
                <button
                  key={lbl}
                  type="button"
                  onClick={() => setCameraPresetTrigger({ key: Date.now(), pos })}
                  className="rounded border border-slate-800 px-2 py-0.5 text-slate-300 hover:text-white"
                >
                  {lbl}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2">
              <select
                value={bgPreset}
                onChange={(e) => setBgPreset(e.target.value)}
                className="rounded border border-slate-800 bg-obsidian-900 px-1.5 py-0.5 text-[10px] text-slate-200"
              >
                <option value="obsidian">Obsidian Bg</option>
                <option value="blueprint">Blueprint Bg</option>
                <option value="studio">Studio Grey</option>
                <option value="daylight">Daylight Bg</option>
              </select>
              <label className="inline-flex items-center gap-1 text-slate-300">
                <input type="checkbox" checked={shadows} onChange={(e) => setShadows(e.target.checked)} />
                Shadows
              </label>
            </div>
          </div>

          <div className="relative flex-1 min-h-[420px]">
            <Canvas shadows={shadows} gl={{ preserveDrawingBuffer: true }}>
              <color attach="background" args={[BG_PRESETS[bgPreset] || "#06090f"]} />
              {cameraMode === "perspective" ? (
                <PerspectiveCamera makeDefault position={[140, 95, 140]} fov={42} near={0.5} far={2500} />
              ) : (
                <OrthographicCamera makeDefault position={[140, 95, 140]} zoom={3} near={-1000} far={2500} />
              )}

              <ambientLight intensity={0.45} />
              <directionalLight position={[120, 180, 110]} intensity={1.4} castShadow={shadows} />
              <pointLight position={[-90, 70, -80]} intensity={0.5} color="#38bdf8" />
              <Environment preset="studio" />

              <TurntableGroup autoRotate={autoRotate}>
                {rootParts.map((part) => (
                  <CadPartNode
                    key={part.id}
                    part={part}
                    allParts={scene.parts}
                    selectedId={selectedPartId}
                    wireframe={wireframe}
                    explodeFactor={explodeFactor}
                    hiddenLayers={hiddenLayers}
                    onSelect={setSelectedPartId}
                    onPointPick={
                      measureMode
                        ? (pt) => setMeasurePts((prev) => (prev.length >= 2 ? [pt] : [...prev, pt]))
                        : undefined
                    }
                    registerObjectRef={(id, obj) => {
                      partRefs.current[id] = obj;
                    }}
                  />
                ))}
                {refMesh && <primitive object={refMesh} />}
              </TurntableGroup>

              {selectedObj3D && !measureMode && !autoRotate && (
                <TransformControls
                  object={selectedObj3D}
                  mode={transformMode}
                  onMouseUp={() => {
                    if (!selectedPartId || !partRefs.current[selectedPartId]) return;
                    const o = partRefs.current[selectedPartId]!;
                    const r2d = 180 / Math.PI;
                    updateSelectedPart((p) => ({
                      ...p,
                      transform: {
                        position: [
                          Number(o.position.x.toFixed(2)),
                          Number(o.position.y.toFixed(2)),
                          Number(o.position.z.toFixed(2)),
                        ],
                        rotation: [
                          Number((o.rotation.x * r2d).toFixed(1)),
                          Number((o.rotation.y * r2d).toFixed(1)),
                          Number((o.rotation.z * r2d).toFixed(1)),
                        ],
                        scale: [
                          Number(o.scale.x.toFixed(2)),
                          Number(o.scale.y.toFixed(2)),
                          Number(o.scale.z.toFixed(2)),
                        ],
                      },
                    }));
                  }}
                />
              )}

              {measurePts.length === 2 && (
                <Line points={measurePts} color="#f59e0b" lineWidth={2} />
              )}

              <Grid
                args={[400, 400]}
                cellSize={10}
                cellThickness={0.5}
                cellColor="#1e293b"
                sectionSize={50}
                sectionThickness={1}
                sectionColor="#0ea5e9"
                fadeDistance={420}
                position={[0, -14, 0]}
              />
              <OrbitControls makeDefault enableDamping dampingFactor={0.08} />
              <GizmoHelper alignment="bottom-right" margin={[56, 56]}>
                <GizmoViewport labelColor="white" axisHeadScale={0.85} />
              </GizmoHelper>
              <ViewportHelpers
                cameraPresetTrigger={cameraPresetTrigger}
                screenshotTrigger={screenshotTrigger}
                designName={designNameInput}
              />
            </Canvas>

            <div className="pointer-events-none absolute bottom-2 left-2 rounded-lg border border-slate-800/90 bg-obsidian-950/85 px-2.5 py-1 font-mono text-[10px] text-slate-300">
              {measureMode
                ? measureDistance !== null
                  ? `Measured Distance: ${measureDistance.toFixed(2)} mm`
                  : `Measure Mode: click ${2 - measurePts.length} point(s) on parts`
                : `Units: mm · ${refMeshName ? `Ref: ${refMeshName} · ` : ""}Select object for Transform Gizmo`}
            </div>
          </div>
        </div>

        {/* Right: Parametric, Assembly, AI Generation, Analysis & Export Inspector */}
        <div className="panel-surface flex flex-col rounded-2xl p-3 lg:col-span-4 overflow-y-auto max-h-[680px] space-y-3">
          <div className="grid grid-cols-4 gap-1">
            {(
              [
                ["params", "Params"],
                ["assembly", "Assembly"],
                ["generate", "Generate"],
                ["analysis", "Export"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setInspectorTab(id)}
                className={`rounded-lg border py-1.5 text-[11px] font-medium ${
                  inspectorTab === id
                    ? "border-electric-500/50 bg-electric-500/15 text-electric-300"
                    : "border-slate-800 bg-obsidian-950 text-slate-400"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {inspectorTab === "params" && (
            <div className="space-y-3 text-xs">
              {!selectedPart ? (
                <p className="text-slate-400">Click any part in the viewport or Assembly Tree to edit its parameters.</p>
              ) : (
                <>
                  <div className="flex items-center justify-between gap-2">
                    <input
                      type="text"
                      value={selectedPart.name}
                      onChange={(e) => updateSelectedPart((p) => ({ ...p, name: e.target.value }))}
                      className="flex-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs font-semibold text-white"
                    />
                    <button
                      type="button"
                      onClick={handleDeleteSelectedPart}
                      className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-1.5 text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <div className="grid grid-cols-3 gap-1.5">
                    {(["length", "width", "height", "thickness", "diameter", "wall_thickness", "bore_diameter", "teeth", "mounting_points"] as const).map(
                      (paramKey) => {
                        if (!(paramKey in selectedPart.params) && !["length", "width", "height"].includes(paramKey)) {
                          return null;
                        }
                        return (
                          <label key={paramKey} className="space-y-0.5 text-[10px] text-slate-400">
                            <span className="capitalize">{paramKey.replace(/_/g, " ")}</span>
                            <input
                              type="number"
                              step={paramKey === "teeth" || paramKey === "mounting_points" ? 1 : 0.5}
                              value={Number(selectedPart.params[paramKey] ?? 0)}
                              onChange={(e) =>
                                updateSelectedPart((p) => ({
                                  ...p,
                                  params: { ...p.params, [paramKey]: Number(e.target.value) },
                                }))
                              }
                              className="w-full rounded border border-slate-800 bg-obsidian-950 px-2 py-1 text-xs text-slate-100"
                            />
                          </label>
                        );
                      }
                    )}
                    <label className="space-y-0.5 text-[10px] text-slate-400">
                      <span>Tolerance (mm)</span>
                      <input
                        type="number"
                        step={0.05}
                        value={selectedPart.tolerance_mm}
                        onChange={(e) =>
                          updateSelectedPart((p) => ({ ...p, tolerance_mm: Number(e.target.value) }))
                        }
                        className="w-full rounded border border-slate-800 bg-obsidian-950 px-2 py-1 text-xs text-slate-100"
                      />
                    </label>
                  </div>

                  <div className="space-y-1.5 border-t border-slate-800 pt-2">
                    <div className="text-[10px] font-semibold uppercase text-slate-400">Position (mm)</div>
                    <div className="grid grid-cols-3 gap-1.5">
                      {["X", "Y", "Z"].map((ax, i) => (
                        <input
                          key={ax}
                          type="number"
                          step={1}
                          value={selectedPart.transform.position[i]}
                          onChange={(e) => {
                            const next: [number, number, number] = [...selectedPart.transform.position];
                            next[i] = Number(e.target.value);
                            updateSelectedPart((p) => ({
                              ...p,
                              transform: { ...p.transform, position: next },
                            }));
                          }}
                          className="rounded border border-slate-800 bg-obsidian-950 px-2 py-1 text-xs text-slate-100"
                        />
                      ))}
                    </div>
                  </div>

                  <div className="space-y-1.5 border-t border-slate-800 pt-2">
                    <div className="text-[10px] font-semibold uppercase text-slate-400">Material & Rendering</div>
                    <select
                      value={selectedPart.material_id}
                      onChange={(e) => {
                        const mid = e.target.value;
                        const mat = capabilities?.materials?.[mid];
                        updateSelectedPart((p) => ({
                          ...p,
                          material_id: mid,
                          color: mat?.color || p.color,
                          metalness: mat?.metalness ?? p.metalness,
                          roughness: mat?.roughness ?? p.roughness,
                        }));
                      }}
                      className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-100"
                    >
                      {Object.entries(capabilities?.materials || { abs_plastic: { label: "ABS Enclosure Plastic" } }).map(
                        ([id, m]) => (
                          <option key={id} value={id}>
                            {m.label}
                          </option>
                        )
                      )}
                    </select>
                    <div className="flex items-center gap-2">
                      <input
                        type="color"
                        value={selectedPart.color}
                        onChange={(e) => updateSelectedPart((p) => ({ ...p, color: e.target.value }))}
                        className="h-7 w-10 rounded border border-slate-800 bg-obsidian-950"
                      />
                      <span className="text-[11px] text-slate-400">
                        Metal: {selectedPart.metalness.toFixed(2)} · Rough: {selectedPart.roughness.toFixed(2)}
                      </span>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}

          {inspectorTab === "assembly" && (
            <div className="space-y-3 text-xs">
              {selectedPart ? (
                <>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Parent Part (Hierarchy)</label>
                    <select
                      value={selectedPart.parent_id || ""}
                      onChange={(e) =>
                        updateSelectedPart((p) => ({ ...p, parent_id: e.target.value || null }))
                      }
                      className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-100"
                    >
                      <option value="">None (Root Assembly)</option>
                      {scene.parts
                        .filter((p) => p.id !== selectedPart.id)
                        .map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name}
                          </option>
                        ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Joint Definition</label>
                    <div className="grid grid-cols-2 gap-2">
                      <select
                        value={selectedPart.joint.type}
                        onChange={(e) =>
                          updateSelectedPart((p) => ({
                            ...p,
                            joint: { ...p.joint, type: e.target.value as "fixed" | "revolute" | "slider" },
                          }))
                        }
                        className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-xs text-slate-100"
                      >
                        <option value="fixed">Fixed Joint</option>
                        <option value="revolute">Revolute Joint (deg)</option>
                        <option value="slider">Slider Joint (mm)</option>
                      </select>
                      <select
                        value={selectedPart.joint.axis}
                        onChange={(e) =>
                          updateSelectedPart((p) => ({
                            ...p,
                            joint: { ...p.joint, axis: e.target.value as "x" | "y" | "z" },
                          }))
                        }
                        className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-xs text-slate-100"
                      >
                        <option value="x">X Axis</option>
                        <option value="y">Y Axis</option>
                        <option value="z">Z Axis</option>
                      </select>
                    </div>
                  </div>

                  {selectedPart.joint.type !== "fixed" && (
                    <div>
                      <label className="mb-1 flex justify-between text-[11px] text-slate-300">
                        <span>Joint Motion</span>
                        <span className="font-mono">{selectedPart.joint.current_value}</span>
                      </label>
                      <input
                        type="range"
                        min={selectedPart.joint.min_limit ?? -90}
                        max={selectedPart.joint.max_limit ?? 90}
                        step={1}
                        value={selectedPart.joint.current_value}
                        onChange={(e) =>
                          updateSelectedPart((p) => ({
                            ...p,
                            joint: { ...p.joint, current_value: Number(e.target.value) },
                          }))
                        }
                        className="w-full accent-electric-400"
                      />
                    </div>
                  )}
                </>
              ) : (
                <p className="text-slate-400">Select a part to configure parent-child hierarchy and joints.</p>
              )}

              {versions.length > 0 && (
                <div className="border-t border-slate-800 pt-2 space-y-1.5">
                  <div className="text-[11px] font-semibold text-gold-300">Design Version History</div>
                  {versions.slice(0, 6).map((v) => (
                    <div key={v.id} className="flex items-center justify-between rounded-lg bg-obsidian-950 px-2.5 py-1.5 text-[11px]">
                      <div>
                        <span className="font-mono text-electric-300">v{v.version_number}</span> · {v.commit_note}
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRestoreVersion(v.id)}
                        className="text-[10px] text-gold-300 hover:underline"
                      >
                        Restore
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {inspectorTab === "generate" && (
            <form onSubmit={handleGenerate} className="space-y-3 text-xs">
              <div className="rounded-xl border border-slate-800 bg-obsidian-950/80 p-2.5 text-[11px] text-slate-400">
                <strong className="text-slate-200">Generation Transparency:</strong> Parametric & AI-assisted pipelines build editable mechanical primitives. They do not claim manufacturing readiness without dimensional/DFM validation.
                {!aiStatus?.configured && " (AI modes require a configured API key in backend/.env.)"}
              </div>
              <select
                value={genMode}
                onChange={(e) => setGenMode(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-100"
              >
                <option value="parametric">Parametric Enclosure CAD Builder</option>
                <option value="ai_parametric">AI-Assisted Parametric Shape Generation</option>
                <option value="sketch_to_3d">Sketch-to-3D Parametric Workflow</option>
                <option value="modify_existing">Modify Current Selected Design (AI)</option>
                <option value="text_to_3d_external">External Text-to-3D Service (Meshy/Tripo)</option>
                <option value="image_to_3d_external">External Image-to-3D Service (Meshy/Tripo)</option>
              </select>
              <textarea
                rows={4}
                required
                value={genPrompt}
                onChange={(e) => setGenPrompt(e.target.value)}
                placeholder="Describe the enclosure, gear train, mounting geometry, or modification..."
                className="w-full rounded-xl border border-slate-800 bg-obsidian-950 p-2.5 text-xs text-slate-100"
              />
              {(genMode === "sketch_to_3d" || genMode === "image_to_3d_external") && (
                <label className="flex cursor-pointer items-center justify-between rounded-lg border border-dashed border-slate-700 bg-obsidian-950 px-3 py-2 text-[11px] text-slate-300">
                  <span>{genSketch ? genSketch.name : "Upload concept sketch / reference image"}</span>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      const reader = new FileReader();
                      reader.onload = () => {
                        const s = String(reader.result || "");
                        setGenSketch({
                          name: f.name,
                          mime: f.type,
                          base64: s.includes(",") ? s.split(",")[1] : s,
                        });
                      };
                      reader.readAsDataURL(f);
                    }}
                    className="hidden"
                  />
                </label>
              )}
              <button
                type="submit"
                disabled={generating || genPrompt.trim().length < 3}
                className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-electric-500 px-3 py-2 text-xs font-semibold text-obsidian-950 hover:bg-electric-400 disabled:opacity-50"
              >
                {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                Generate 3D CAD Assembly
              </button>
            </form>
          )}

          {inspectorTab === "analysis" && (
            <div className="space-y-3 text-xs">
              <button
                type="button"
                disabled={analyzing}
                onClick={handleRunAnalysis}
                className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-electric-500/40 bg-electric-500/15 py-2 font-semibold text-electric-300 hover:bg-electric-500/25"
              >
                {analyzing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                Run Approximate Design Analysis
              </button>

              {activeDesign?.analysis_json && (
                <div className="space-y-1.5 rounded-xl border border-slate-800 bg-obsidian-950 p-3 text-[11px]">
                  <div className="font-semibold text-amber-300">
                    Approximate Mesh Metrics (Not Manufacturing-Validated)
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Dimensions (mm)</span>
                    <span className="font-mono text-slate-200">
                      {(activeDesign.analysis_json.bounding_box_mm?.dimensions || []).join(" × ")}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Approx. Volume</span>
                    <span className="font-mono text-slate-200">
                      {activeDesign.analysis_json.approximate_volume_mm3} mm³
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Approx. Surface Area</span>
                    <span className="font-mono text-slate-200">
                      {activeDesign.analysis_json.approximate_surface_area_mm2} mm²
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Approx. Mass</span>
                    <span className="font-mono text-slate-200">
                      {activeDesign.analysis_json.approximate_mass_g} g
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Center of Mass (mm)</span>
                    <span className="font-mono text-slate-200">
                      [{(activeDesign.analysis_json.center_of_mass_mm || []).join(", ")}]
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Part Count / Clearances</span>
                    <span className="font-mono text-slate-200">
                      {activeDesign.analysis_json.part_count} parts ·{" "}
                      {(activeDesign.analysis_json.clearance_checks || []).length} alerts
                    </span>
                  </div>
                </div>
              )}

              <div className="space-y-2 border-t border-slate-800 pt-2">
                <div className="font-semibold text-white">CAD / 3D Format Export</div>
                <select
                  value={exportFormat}
                  onChange={(e) => setExportFormat(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-100"
                >
                  {Object.entries(capabilities?.supported_export_formats || {}).map(([fmt, info]) => (
                    <option key={fmt} value={fmt}>
                      {fmt.toUpperCase()} — {info.supported ? "Supported" : "Requires External CAD"}
                    </option>
                  ))}
                </select>
                {capabilities?.supported_export_formats?.[exportFormat] && (
                  <p className="text-[10px] text-slate-400">
                    {capabilities.supported_export_formats[exportFormat].engine}:{" "}
                    {capabilities.supported_export_formats[exportFormat].notes}
                  </p>
                )}
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    disabled={exporting || !activeDesign}
                    onClick={() => handleExport(false)}
                    className="inline-flex items-center justify-center gap-1 rounded-xl bg-gold-500 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download
                  </button>
                  <button
                    type="button"
                    disabled={exporting || !activeDesign || !activeProject}
                    onClick={() => handleExport(true)}
                    className="inline-flex items-center justify-center gap-1 rounded-xl border border-electric-500/40 bg-electric-500/15 py-2 text-xs font-semibold text-electric-300 disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save to Vault
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
