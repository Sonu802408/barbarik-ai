import React, { useCallback, useEffect, useMemo, useState } from "react";
import hljs from "highlight.js";
import "highlight.js/styles/github-dark.css";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  Download,
  FileCode2,
  FolderPlus,
  HardDriveUpload,
  Lock,
  Microchip,
  Play,
  Plus,
  Radio,
  RefreshCw,
  Save,
  ShieldAlert,
  Smartphone,
  Stethoscope,
  Terminal,
  Trash2,
  Wrench,
} from "lucide-react";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import { api, ApiError } from "../lib/api";
import type {
  AIProviderStatus,
  CircuitDesign,
  FirmwareCapabilities,
  FirmwareFileEntry,
  FirmwareLocalDiagnostics,
  FirmwareProject,
  FirmwareRelease,
  ProjectDetail,
} from "../types";

interface FirmwareLabViewProps {
  activeProject: ProjectDetail | null;
  aiStatus: AIProviderStatus | null;
  onUpdated?: () => Promise<void> | void;
}

type FirmwareTab = "ide" | "comms" | "companion" | "tinyml" | "ota" | "ai";
type IdeBottomTab = "build" | "errors" | "serial" | "pinout";

const PROTOCOLS = [
  "usb_serial",
  "uart",
  "i2c",
  "spi",
  "ble",
  "wifi",
  "mqtt",
  "http",
  "websocket",
  "can",
] as const;

const COMPANION_FEATURES = [
  { id: "pairing", label: "Device Pairing" },
  { id: "dashboard", label: "Device Dashboard" },
  { id: "sensor_monitoring", label: "Sensor Monitoring" },
  { id: "configuration", label: "Device Config" },
  { id: "remote_commands", label: "Remote Commands" },
  { id: "notifications", label: "Notifications" },
  { id: "ota_updates", label: "Firmware Updates" },
  { id: "data_visualization", label: "Data Visualization" },
];

const AI_CODE_KINDS = [
  { id: "firmware", label: "Full Firmware Application" },
  { id: "sensor_driver", label: "Sensor Driver (I2C/SPI/ADC)" },
  { id: "motor_control", label: "Motor Control (PWM/PID/FOC)" },
  { id: "display_code", label: "Display / OLED / TFT Driver" },
  { id: "ble_app", label: "BLE GATT Service Application" },
  { id: "wifi_app", label: "Wi-Fi Provisioning & Station" },
  { id: "iot_communication", label: "IoT MQTT / HTTP / WS Client" },
  { id: "power_management", label: "Deep-Sleep & Power Management" },
  { id: "device_configuration", label: "NVS / Device Configuration" },
  { id: "calibration_routine", label: "Sensor Calibration Routine" },
];

export const FirmwareLabView: React.FC<FirmwareLabViewProps> = ({
  activeProject,
  aiStatus,
  onUpdated,
}) => {
  const [caps, setCaps] = useState<FirmwareCapabilities | null>(null);
  const [projectsList, setProjectsList] = useState<FirmwareProject[]>([]);
  const [circuits, setCircuits] = useState<CircuitDesign[]>([]);
  const [selectedFw, setSelectedFw] = useState<FirmwareProject | null>(null);
  const [releases, setReleases] = useState<FirmwareRelease[]>([]);

  const [tab, setTab] = useState<FirmwareTab>("ide");
  const [ideBottomTab, setIdeBottomTab] = useState<IdeBottomTab>("build");
  const [activeFileIdx, setActiveFileIdx] = useState(0);
  const [newFilePath, setNewFilePath] = useState("");

  // New firmware project form
  const [newName, setNewName] = useState("Edge Controller FW");
  const [newBoardId, setNewBoardId] = useState("esp32_devkit");
  const [newFramework, setNewFramework] = useState("arduino");
  const [newCircuitId, setNewCircuitId] = useState("");

  // Build / Port / Settings state
  const [selectedPort, setSelectedPort] = useState("");
  const [baudRate, setBaudRate] = useState(115200);
  const [building, setBuilding] = useState(false);

  // Serial monitor state
  const [serialTx, setSerialTx] = useState("STATUS");
  const [serialEnding, setSerialEnding] = useState<"\\n" | "\\r\\n" | "none">("\\n");
  const [serialLines, setSerialLines] = useState<string[]>([]);

  // Comms state
  const [commProto, setCommProto] = useState<string>("usb_serial");
  const [commTarget, setCommTarget] = useState("mqtt://broker.local/device");
  const [commPayload, setCommPayload] = useState('{"status":"ping"}');

  // Companion App state
  const [compPlatform, setCompPlatform] = useState("web_serial_ble");
  const [compDeviceName, setCompDeviceName] = useState("BarbarikGadget");
  const [compFeatures, setCompFeatures] = useState<string[]>(COMPANION_FEATURES.map((f) => f.id));

  // TinyML state
  const [mlTask, setMlTask] = useState("anomaly_detection");
  const [mlQuant, setMlQuant] = useState("int8");
  const [mlFeatures, setMlFeatures] = useState(6);
  const [mlClasses, setMlClasses] = useState(4);
  const [mlSampleRate, setMlSampleRate] = useState(100);
  const [mlParamsK, setMlParamsK] = useState(24);

  // OTA & Device Management state
  const [relVersion, setRelVersion] = useState("1.0.0");
  const [relChangelog, setRelChangelog] = useState("Initial validated firmware release.");
  const [relSecret, setRelSecret] = useState("barbarik-dev-ota-key");
  const [otaVerifyMsg, setOtaVerifyMsg] = useState<string | null>(null);
  const [devId, setDevId] = useState("esp32_devkit-001");
  const [devUid, setDevUid] = useState("UNPROVISIONED");
  const [devSlot, setDevSlot] = useState("ota_0");
  const [devStatus, setDevStatus] = useState("staged");
  const [devChannel, setDevChannel] = useState("dev");
  const [devConfigText, setDevConfigText] = useState('{\n  "telemetry_interval_ms": 1000,\n  "ota_auto_verify": true\n}');

  // AI Code, Local Diagnostics & Debug state
  const [aiKind, setAiKind] = useState("firmware");
  const [aiPrompt, setAiPrompt] = useState("");
  const [aiSerialLogs, setAiSerialLogs] = useState("");
  const [aiCompilerErr, setAiCompilerErr] = useState("");
  const [aiOutput, setAiOutput] = useState<string | null>(null);
  const [suggestedFiles, setSuggestedFiles] = useState<FirmwareFileEntry[]>([]);
  const [localDiag, setLocalDiag] = useState<FirmwareLocalDiagnostics | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    try {
      const [c, list, cirRes] = await Promise.all([
        api.getFirmwareCapabilities(),
        api.listFirmwareProjects(activeProject?.id),
        api.listCircuits(activeProject?.id),
      ]);
      setCaps(c);
      setProjectsList(list.items);
      setCircuits(cirRes.items);
      if (list.items.length > 0) {
        const first = list.items[0];
        setSelectedFw((prev) => list.items.find((x) => x.id === prev?.id) || first);
      } else {
        setSelectedFw(null);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to initialize Firmware Lab.");
    }
  }, [activeProject?.id]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    if (selectedFw) {
      setSelectedPort(selectedFw.port_name || "");
      setBaudRate(Number(selectedFw.settings_json?.baud_rate || 115200));
      const ota = (selectedFw.ota_manifest_json || {}) as Record<string, unknown>;
      setDevId(String(ota.device_id || `${selectedFw.board_id}-001`));
      setDevUid(String(ota.hardware_uid || "UNPROVISIONED"));
      setDevSlot(String(ota.current_slot || "ota_0"));
      setDevStatus(String(ota.device_status || "unprovisioned"));
      setDevChannel(String(ota.rollout_channel || "dev"));
      if (ota.device_config) {
        setDevConfigText(JSON.stringify(ota.device_config, null, 2));
      }
      api
        .listFirmwareReleases(selectedFw.id)
        .then(setReleases)
        .catch(() => setReleases([]));
    } else {
      setReleases([]);
    }
  }, [selectedFw?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const activeFile: FirmwareFileEntry | null = useMemo(() => {
    const files = selectedFw?.files_json || [];
    return files[activeFileIdx] || files[0] || null;
  }, [selectedFw, activeFileIdx]);

  const highlightedHtml = useMemo(() => {
    if (!activeFile) return "";
    const lang =
      activeFile.language === "python"
        ? "python"
        : activeFile.language === "ini"
        ? "ini"
        : activeFile.language === "cmake"
        ? "cmake"
        : "cpp";
    try {
      return hljs.highlight(activeFile.content || "", { language: lang }).value;
    } catch {
      return hljs.highlightAuto(activeFile.content || "").value;
    }
  }, [activeFile]);

  const activeBoard = useMemo(
    () => caps?.boards.find((b) => b.id === (selectedFw?.board_id || newBoardId)),
    [caps, selectedFw?.board_id, newBoardId]
  );

  const handleScanPorts = async () => {
    try {
      const c = await api.getFirmwareCapabilities();
      setCaps(c);
      setStatusMsg(
        c.physical_device_detected
          ? `Detected ${c.serial_ports.length} serial port(s).`
          : "Port scan complete: no physical USB/UART COM ports attached."
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Port scan failed.");
    }
  };

  const handleCreateFw = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await api.createFirmwareProject({
        name: newName.trim() || "Firmware Project",
        board_id: newBoardId,
        framework: newFramework,
        project_id: activeProject?.id || null,
        circuit_design_id: newCircuitId || null,
      });
      setProjectsList((prev) => [created, ...prev]);
      setSelectedFw(created);
      setActiveFileIdx(0);
      setStatusMsg(`Initialized '${created.name}' for ${created.board_id} (${created.framework}).`);
      await onUpdated?.();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create firmware project.");
    }
  };

  const handleUpdateFileContent = (content: string) => {
    if (!selectedFw || !activeFile) return;
    const updatedFiles = selectedFw.files_json.map((f, idx) =>
      idx === activeFileIdx ? { ...f, content } : f
    );
    setSelectedFw({ ...selectedFw, files_json: updatedFiles });
  };

  const handleAddFile = () => {
    if (!selectedFw || !newFilePath.trim()) return;
    const p = newFilePath.trim();
    if (selectedFw.files_json.some((f) => f.path === p)) {
      setErrorMsg(`File '${p}' already exists in workspace.`);
      return;
    }
    const lang = p.endsWith(".py") ? "python" : p.endsWith(".ini") ? "ini" : p.endsWith(".c") ? "c" : "cpp";
    const nextFiles = [...selectedFw.files_json, { path: p, language: lang, content: `// ${p}\n` }];
    setSelectedFw({ ...selectedFw, files_json: nextFiles });
    setActiveFileIdx(nextFiles.length - 1);
    setNewFilePath("");
  };

  const handleDeleteFile = (idxToRemove: number) => {
    if (!selectedFw || selectedFw.files_json.length <= 1) return;
    const nextFiles = selectedFw.files_json.filter((_, idx) => idx !== idxToRemove);
    setSelectedFw({ ...selectedFw, files_json: nextFiles });
    setActiveFileIdx(Math.max(0, Math.min(activeFileIdx, nextFiles.length - 1)));
  };

  const handleSaveChanges = async () => {
    if (!selectedFw) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await api.updateFirmwareProject(selectedFw.id, {
        board_id: selectedFw.board_id,
        framework: selectedFw.framework,
        version: selectedFw.version,
        port_name: selectedPort,
        files_json: selectedFw.files_json,
        settings_json: { ...selectedFw.settings_json, baud_rate: baudRate },
      });
      setSelectedFw(updated);
      setProjectsList((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      setStatusMsg("Firmware sources & project settings saved.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Save failed.");
    }
  };

  const handleBuild = async (strictTarget: boolean) => {
    if (!selectedFw) return;
    setBuilding(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.updateFirmwareProject(selectedFw.id, {
        board_id: selectedFw.board_id,
        framework: selectedFw.framework,
        version: selectedFw.version,
        port_name: selectedPort,
        files_json: selectedFw.files_json,
        settings_json: { ...selectedFw.settings_json, baud_rate: baudRate },
      });
      const res = await api.buildFirmwareProject(selectedFw.id, strictTarget);
      setSelectedFw(res);
      setProjectsList((prev) => prev.map((p) => (p.id === res.id ? res : p)));
      if ((res.build_logs_json.errors || []).length > 0) {
        setIdeBottomTab("errors");
      } else {
        setIdeBottomTab("build");
      }
      setStatusMsg(`Validation finished: ${res.build_logs_json.build_status} (${res.build_logs_json.compiler_used})`);
      await onUpdated?.();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Build check failed.");
    } finally {
      setBuilding(false);
    }
  };

  const handleFlash = async () => {
    if (!selectedFw) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.flashFirmwareDevice(selectedFw.id, selectedPort);
      setStatusMsg("Flash initiated.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Flash unavailable.");
    }
  };

  const handleSerialSend = async () => {
    if (!selectedFw || !serialTx.trim()) return;
    setErrorMsg(null);
    const ts = new Date().toLocaleTimeString();
    try {
      const updated = await api.configureFirmwareComm(selectedFw.id, {
        protocol: "usb_serial",
        target: selectedPort || "UNCONNECTED",
        payload: serialTx,
      });
      setSelectedFw(updated);
      const latestLog = updated.comm_config_json?.logs?.[0];
      setSerialLines((prev) => [
        `[${ts}] TX (${baudRate} baud, ${serialEnding}): ${serialTx}`,
        `[${ts}] SYS: ${latestLog?.message || "Staged serial message."}`,
        ...prev.slice(0, 48),
      ]);
      setSerialTx("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Serial send failed.");
    }
  };

  const handleRunLocalDiagnostics = async () => {
    if (!selectedFw) return;
    setErrorMsg(null);
    try {
      const errSummary = (selectedFw.build_logs_json.errors || [])
        .map((e) => `${e.file}:${e.line} [${e.rule}] ${e.message}`)
        .join("\n");
      const diag = await api.runLocalFirmwareDiagnostics(selectedFw.id, {
        compiler_errors: aiCompilerErr || errSummary,
        serial_logs: aiSerialLogs,
      });
      setLocalDiag(diag);
      setTab("ai");
      setStatusMsg("Local static & architecture diagnostics completed.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Diagnostics failed.");
    }
  };

  const handleExportToVault = async (format: string) => {
    if (!selectedFw) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const pf = await api.saveFirmwareArtifactToProject(selectedFw.id, format, activeFile?.path);
      setStatusMsg(`Saved '${pf.original_filename}' to Project Vault.`);
      await onUpdated?.();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Vault export failed.");
    }
  };

  const handleApplySuggestedFiles = async () => {
    if (!selectedFw || suggestedFiles.length === 0) return;
    const merged = [...selectedFw.files_json];
    for (const sf of suggestedFiles) {
      const existingIdx = merged.findIndex((f) => f.path === sf.path);
      if (existingIdx >= 0) {
        merged[existingIdx] = sf;
      } else {
        merged.push(sf);
      }
    }
    const updated = await api.updateFirmwareProject(selectedFw.id, { files_json: merged });
    setSelectedFw(updated);
    setProjectsList((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    setStatusMsg(`Applied ${suggestedFiles.length} AI-generated file(s) to '${selectedFw.name}'.`);
    setTab("ide");
  };

  const errorsCount = selectedFw?.build_logs_json?.errors?.length || 0;
  const warningsCount = selectedFw?.build_logs_json?.warnings?.length || 0;

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {/* Header & Host Toolchain Strip */}
      <section className="panel-surface gold-accent-border rounded-2xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 font-mono text-xs text-gold-300">
              <Microchip className="h-4 w-4" />
              STEP 7 · FIRMWARE, SOFTWARE & EMBEDDED DEVELOPMENT LAB
            </div>
            <h1 className="mt-1 text-xl font-bold text-white">
              Embedded IDE, Communication Bus, Companion App, TinyML & OTA Console
            </h1>
            <p className="mt-1 text-xs text-slate-400">
              Supports Arduino, ESP32/ESP32-S3, ESP8266, STM32, Raspberry Pi Pico / RP2040 with real toolchain probing, AST/compiler syntax validation, static pin auditing, and honest USB COM port detection.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
            <span
              className={`rounded-lg border px-2.5 py-1 ${
                caps?.physical_device_detected
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-300"
              }`}
            >
              USB Hardware: {caps?.physical_device_detected ? `${caps.serial_ports.length} Port(s)` : "No Physical Device Connected"}
            </span>
          </div>
        </div>

        {caps && (
          <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-800/80 pt-3 font-mono text-[10px]">
            {Object.entries(caps.tools).map(([k, v]) => {
              const runnable = v.runnable ?? v.installed;
              return (
                <span
                  key={k}
                  title={v.error || v.version || v.path || "Not installed"}
                  className={`rounded border px-2 py-0.5 ${
                    runnable
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                      : v.installed
                      ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
                      : "border-slate-700 bg-obsidian-950 text-slate-500"
                  }`}
                >
                  {k}: {runnable ? "READY" : v.installed ? "INSTALLED (UNRUNNABLE)" : "NOT INSTALLED"}
                </span>
              );
            })}
          </div>
        )}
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

      {/* Top Project Selector / Creator Bar */}
      <section className="panel-surface rounded-2xl p-4">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="md:col-span-4">
            <label className="mb-1 block text-xs text-slate-400">Active Firmware Workspace</label>
            <div className="flex gap-2">
              <select
                value={selectedFw?.id || ""}
                onChange={(e) => {
                  const found = projectsList.find((p) => p.id === e.target.value) || null;
                  setSelectedFw(found);
                  setActiveFileIdx(0);
                  setLocalDiag(null);
                }}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-xs text-white"
              >
                {projectsList.length === 0 && <option value="">No firmware projects yet</option>}
                {projectsList.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.board_id} · {p.framework} · v{p.version})
                  </option>
                ))}
              </select>
              {selectedFw && (
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteFirmwareProject(selectedFw.id);
                    const rest = projectsList.filter((p) => p.id !== selectedFw.id);
                    setProjectsList(rest);
                    setSelectedFw(rest[0] || null);
                  }}
                  className="rounded-lg border border-slate-700 px-2.5 text-slate-400 hover:text-rose-400"
                  title="Delete Firmware Workspace"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          <form onSubmit={handleCreateFw} className="grid gap-2 sm:grid-cols-5 md:col-span-8">
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">New FW Name</label>
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-2 text-xs text-white"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Target MCU</label>
              <select
                value={newBoardId}
                onChange={(e) => setNewBoardId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-2 text-xs text-white"
              >
                {(caps?.boards || []).map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Framework</label>
              <select
                value={newFramework}
                onChange={(e) => setNewFramework(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-2 text-xs text-white"
              >
                {(caps?.supported_frameworks || []).map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Seed Circuit</label>
              <select
                value={newCircuitId}
                onChange={(e) => setNewCircuitId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-2 text-xs text-slate-200"
              >
                <option value="">None</option>
                {circuits.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} (v{c.version})
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-2 text-xs font-semibold text-obsidian-950"
              >
                <Plus className="h-3.5 w-3.5" /> Initialize FW
              </button>
            </div>
          </form>
        </div>
      </section>

      {/* Navigation Sub-tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "ide", label: "IDE, Build & Validation", icon: FileCode2 },
          { id: "comms", label: "Device Comms & Buses", icon: Radio },
          { id: "companion", label: "Companion App Scaffold", icon: Smartphone },
          { id: "tinyml", label: "Edge AI / TinyML", icon: Cpu },
          { id: "ota", label: "OTA & Device Mgmt", icon: Lock },
          { id: "ai", label: "AI Code Gen & Diagnostics", icon: Bot },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as FirmwareTab)}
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

      {!selectedFw && tab !== "ai" ? (
        <div className="panel-surface flex h-56 flex-col items-center justify-center rounded-2xl text-xs text-slate-400">
          Initialize a Firmware Workspace above to edit code, run syntax/compiler validation, configure communications, and manage OTA releases.
        </div>
      ) : (
        <>
          {/* TAB 1: IDE & BUILD */}
          {tab === "ide" && selectedFw && (
            <div className="grid gap-4 lg:grid-cols-12">
              {/* File Explorer & Project Settings */}
              <div className="panel-surface space-y-4 rounded-2xl p-4 lg:col-span-3">
                <div>
                  <div className="mb-2 flex items-center justify-between text-xs font-semibold text-white">
                    <span>File Explorer</span>
                    <span className="font-mono text-[10px] text-slate-400">
                      {selectedFw.files_json.length} file(s)
                    </span>
                  </div>
                  <div className="space-y-1">
                    {selectedFw.files_json.map((f, idx) => (
                      <div key={f.path} className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => setActiveFileIdx(idx)}
                          className={`min-w-0 flex-1 truncate rounded-lg px-2.5 py-1.5 text-left font-mono text-xs ${
                            idx === activeFileIdx
                              ? "border border-electric-500/40 bg-electric-500/20 text-electric-200"
                              : "text-slate-300 hover:bg-slate-800/60"
                          }`}
                        >
                          {f.path}
                        </button>
                        {selectedFw.files_json.length > 1 && (
                          <button
                            type="button"
                            onClick={() => handleDeleteFile(idx)}
                            className="rounded p-1 text-slate-500 hover:text-rose-400"
                            title={`Remove ${f.path}`}
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                  <div className="mt-2 flex gap-1.5">
                    <input
                      value={newFilePath}
                      onChange={(e) => setNewFilePath(e.target.value)}
                      placeholder="src/sensor.cpp"
                      className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white"
                    />
                    <button
                      type="button"
                      onClick={handleAddFile}
                      className="rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1 text-xs text-gold-300"
                      title="Add File"
                    >
                      +
                    </button>
                  </div>
                </div>

                {/* Project Settings */}
                <div className="space-y-2.5 border-t border-slate-800 pt-3 text-xs">
                  <div className="font-semibold text-white">Project Settings & Port</div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Board</label>
                    <select
                      value={selectedFw.board_id}
                      onChange={(e) => setSelectedFw({ ...selectedFw, board_id: e.target.value })}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 text-xs text-white"
                    >
                      {(caps?.boards || []).map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Framework</label>
                    <select
                      value={selectedFw.framework}
                      onChange={(e) => setSelectedFw({ ...selectedFw, framework: e.target.value })}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 text-xs text-white"
                    >
                      {(caps?.supported_frameworks || []).map((f) => (
                        <option key={f.id} value={f.id}>
                          {f.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Firmware Version</label>
                    <input
                      value={selectedFw.version}
                      onChange={(e) => setSelectedFw({ ...selectedFw, version: e.target.value })}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-xs text-white"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between text-[11px] text-slate-400">
                      <span>Serial Port (OS Scan)</span>
                      <button
                        type="button"
                        onClick={handleScanPorts}
                        className="inline-flex items-center gap-1 text-electric-300 hover:text-electric-200"
                      >
                        <RefreshCw className="h-3 w-3" /> Scan
                      </button>
                    </div>
                    <select
                      value={selectedPort}
                      onChange={(e) => setSelectedPort(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-[11px] text-white"
                    >
                      <option value="">No Port Selected</option>
                      {(caps?.serial_ports || []).map((sp) => (
                        <option key={sp.port} value={sp.port}>
                          {sp.port} ({sp.device})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Baud Rate</label>
                    <input
                      type="number"
                      value={baudRate}
                      onChange={(e) => setBaudRate(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1.5 font-mono text-xs text-white"
                    />
                  </div>
                  {activeBoard && (
                    <div className="rounded-lg border border-slate-800 bg-obsidian-950 p-2 text-[11px] text-slate-400">
                      <div className="font-semibold text-gold-300">{activeBoard.mcu}</div>
                      <div>
                        Flash: {activeBoard.flash_kb} KB · SRAM: {activeBoard.sram_kb} KB · {activeBoard.logic_v}V
                      </div>
                      <div className="mt-1">{activeBoard.notes}</div>
                    </div>
                  )}
                </div>
              </div>

              {/* Editor & Build Panel */}
              <div className="panel-surface space-y-4 rounded-2xl p-4 lg:col-span-9">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                  <div className="font-mono text-xs text-electric-300">
                    {activeFile?.path || "No file"} · v{selectedFw.version} · {selectedFw.framework}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleSaveChanges}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-1.5 text-xs text-slate-200 hover:border-electric-400"
                    >
                      <Save className="h-3.5 w-3.5" /> Save
                    </button>
                    <button
                      type="button"
                      disabled={building}
                      onClick={() => handleBuild(false)}
                      className="inline-flex items-center gap-1 rounded-lg bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-1.5 text-xs font-semibold text-obsidian-950"
                    >
                      <Play className="h-3.5 w-3.5" /> Compile & Validate
                    </button>
                    <button
                      type="button"
                      disabled={building}
                      onClick={() => handleBuild(true)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-300"
                    >
                      Strict Target Build
                    </button>
                    <button
                      type="button"
                      onClick={handleFlash}
                      className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-200"
                    >
                      <HardDriveUpload className="h-3.5 w-3.5" /> Upload / Flash
                    </button>
                    <button
                      type="button"
                      onClick={() => api.downloadFirmwareArtifact(selectedFw.id, "source_file", activeFile?.path)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
                    >
                      <Download className="h-3.5 w-3.5" /> Export
                    </button>
                    {activeProject && (
                      <button
                        type="button"
                        onClick={() => handleExportToVault("source_file")}
                        className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1.5 text-xs text-gold-300"
                      >
                        <FolderPlus className="h-3.5 w-3.5" /> Save to Vault
                      </button>
                    )}
                  </div>
                </div>

                {/* Split Editable Code + Syntax Highlighted Preview */}
                {activeFile && (
                  <div className="grid gap-3 xl:grid-cols-2">
                    <div>
                      <div className="mb-1 flex justify-between font-mono text-[11px] text-slate-400">
                        <span>Code Editor (Editable)</span>
                        <span>{activeFile.content.split("\n").length} lines</span>
                      </div>
                      <textarea
                        rows={14}
                        value={activeFile.content}
                        onChange={(e) => handleUpdateFileContent(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Tab") {
                            e.preventDefault();
                            const el = e.currentTarget;
                            const start = el.selectionStart;
                            const end = el.selectionEnd;
                            const nextVal =
                              activeFile.content.substring(0, start) +
                              "    " +
                              activeFile.content.substring(end);
                            handleUpdateFileContent(nextVal);
                            requestAnimationFrame(() => {
                              el.selectionStart = el.selectionEnd = start + 4;
                            });
                          }
                        }}
                        spellCheck={false}
                        className="w-full rounded-xl border border-slate-700 bg-obsidian-950 p-3 font-mono text-xs text-slate-100 focus:border-electric-400 focus:outline-none"
                      />
                    </div>
                    <div>
                      <div className="mb-1 font-mono text-[11px] text-slate-400">Syntax Highlighted View</div>
                      <pre className="h-[296px] overflow-auto rounded-xl border border-slate-800 bg-[#0d1117] p-3 font-mono text-xs text-slate-200">
                        <code
                          className="hljs bg-transparent p-0"
                          dangerouslySetInnerHTML={{ __html: highlightedHtml }}
                        />
                      </pre>
                    </div>
                  </div>
                )}

                {/* Integrated Bottom Workbench Tabs + Memory Panel */}
                <div className="grid gap-3 md:grid-cols-12">
                  <div className="rounded-xl border border-slate-800 bg-obsidian-950/90 p-3 md:col-span-8">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
                      <div className="flex flex-wrap gap-1.5 text-[11px]">
                        {[
                          { id: "build", label: "Build Output" },
                          { id: "errors", label: `Errors & Warnings (${errorsCount}/${warningsCount})` },
                          { id: "serial", label: "Serial Monitor" },
                          { id: "pinout", label: "Pinout & Toolchains" },
                        ].map((bt) => (
                          <button
                            key={bt.id}
                            type="button"
                            onClick={() => setIdeBottomTab(bt.id as IdeBottomTab)}
                            className={`rounded-md px-2.5 py-1 font-mono ${
                              ideBottomTab === bt.id
                                ? "bg-electric-500/20 text-electric-200 border border-electric-500/40"
                                : "text-slate-400 hover:text-slate-200"
                            }`}
                          >
                            {bt.label}
                          </button>
                        ))}
                      </div>
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[10px] uppercase ${
                          selectedFw.build_logs_json.build_status === "failed"
                            ? "bg-rose-500/20 text-rose-300"
                            : "bg-emerald-500/20 text-emerald-300"
                        }`}
                      >
                        {selectedFw.build_logs_json.build_status || "not built"}
                      </span>
                    </div>

                    {ideBottomTab === "build" && (
                      <div className="space-y-1.5 font-mono text-[11px]">
                        <div className="text-slate-400">
                          Compiler: {selectedFw.build_logs_json.compiler_used}
                        </div>
                        <div className="text-slate-500">
                          {selectedFw.build_logs_json.toolchain_note}
                        </div>
                        <div className="max-h-32 overflow-y-auto pt-1 text-slate-300">
                          {(selectedFw.build_logs_json.logs || []).map((l, i) => (
                            <div key={i}>{l}</div>
                          ))}
                        </div>
                      </div>
                    )}

                    {ideBottomTab === "errors" && (
                      <div className="space-y-2">
                        <div className="flex justify-end">
                          <button
                            type="button"
                            onClick={handleRunLocalDiagnostics}
                            className="inline-flex items-center gap-1 rounded-lg border border-electric-500/40 bg-electric-500/15 px-2.5 py-1 text-[11px] font-semibold text-electric-200"
                          >
                            <Stethoscope className="h-3.5 w-3.5" /> Diagnose Errors & Pins
                          </button>
                        </div>
                        <div className="max-h-36 space-y-1 overflow-y-auto">
                          {(selectedFw.build_logs_json.errors || []).map((er, i) => (
                            <div key={`e-${i}`} className="rounded bg-rose-500/15 px-2 py-1 font-mono text-[11px] text-rose-200">
                              [ERROR · {er.rule}] {er.file}:{er.line} — {er.message}
                            </div>
                          ))}
                          {(selectedFw.build_logs_json.warnings || []).map((wn, i) => (
                            <div key={`w-${i}`} className="rounded bg-amber-500/15 px-2 py-1 font-mono text-[11px] text-amber-200">
                              [WARN · {wn.rule}] {wn.file}:{wn.line} — {wn.message}
                            </div>
                          ))}
                          {errorsCount === 0 && warningsCount === 0 && (
                            <div className="font-mono text-[11px] text-emerald-300">
                              No compiler or static analysis errors detected.
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {ideBottomTab === "serial" && (
                      <div className="space-y-2 font-mono text-[11px]">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-slate-400">
                            Port: {selectedPort || "None (Offline)"} · {baudRate} baud
                          </span>
                          <select
                            value={serialEnding}
                            onChange={(e) => setSerialEnding(e.target.value as "\\n" | "\\r\\n" | "none")}
                            className="rounded border border-slate-700 bg-obsidian-900 px-2 py-0.5 text-slate-200"
                          >
                            <option value="\n">LF (\n)</option>
                            <option value="\r\n">CRLF (\r\n)</option>
                            <option value="none">No Line Ending</option>
                          </select>
                          <button
                            type="button"
                            onClick={() => setSerialLines([])}
                            className="ml-auto text-slate-400 hover:text-white"
                          >
                            Clear
                          </button>
                        </div>
                        <div className="flex gap-1.5">
                          <input
                            value={serialTx}
                            onChange={(e) => setSerialTx(e.target.value)}
                            placeholder="Send command over USB serial..."
                            className="flex-1 rounded border border-slate-700 bg-obsidian-900 px-2.5 py-1 text-white"
                          />
                          <button
                            type="button"
                            onClick={handleSerialSend}
                            className="rounded bg-electric-500/20 border border-electric-500/40 px-3 py-1 text-electric-200"
                          >
                            Send
                          </button>
                        </div>
                        <div className="max-h-24 overflow-y-auto rounded border border-slate-800 bg-black/50 p-2 text-slate-300">
                          {serialLines.length === 0 ? (
                            <div className="text-slate-500">
                              Serial Monitor ready. Connect physical microcontroller via USB to stream live telemetry.
                            </div>
                          ) : (
                            serialLines.map((ln, idx) => <div key={idx}>{ln}</div>)
                          )}
                        </div>
                      </div>
                    )}

                    {ideBottomTab === "pinout" && activeBoard && (
                      <div className="space-y-2 text-[11px]">
                        <div className="grid grid-cols-2 gap-1.5 font-mono sm:grid-cols-3">
                          {Object.entries(activeBoard.default_pins).map(([pinName, gpio]) => (
                            <div key={pinName} className="rounded border border-slate-800 bg-obsidian-900 px-2 py-1 text-slate-300">
                              <span className="text-gold-300">{pinName}:</span> GPIO {gpio}
                            </div>
                          ))}
                        </div>
                        <div className="text-slate-400">
                          Required tools: {activeBoard.required_tools.join(", ")}
                        </div>
                        {caps?.install_notes && (
                          <div className="rounded border border-slate-800 bg-obsidian-900 p-2 font-mono text-[10px] text-slate-400">
                            {Object.entries(caps.install_notes).map(([tool, hint]) => (
                              <div key={tool}>
                                <span className="text-electric-300">{tool}:</span> {hint}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-obsidian-950/90 p-3 text-xs md:col-span-4">
                    <div className="font-semibold text-gold-300">Memory & Dependencies</div>
                    {selectedFw.build_logs_json.memory_usage && (
                      <div className="mt-2 space-y-2 font-mono text-[11px]">
                        <div>
                          <div className="flex justify-between text-slate-300">
                            <span>Flash ({selectedFw.build_logs_json.memory_usage.measurement_mode})</span>
                            <span>{selectedFw.build_logs_json.memory_usage.flash_pct}%</span>
                          </div>
                          <div className="mt-1 h-1.5 rounded bg-slate-800">
                            <div
                              className="h-full rounded bg-electric-400"
                              style={{ width: `${Math.min(100, selectedFw.build_logs_json.memory_usage.flash_pct)}%` }}
                            />
                          </div>
                        </div>
                        <div>
                          <div className="flex justify-between text-slate-300">
                            <span>SRAM ({selectedFw.build_logs_json.memory_usage.estimated_ram_bytes} B)</span>
                            <span>{selectedFw.build_logs_json.memory_usage.ram_pct}%</span>
                          </div>
                          <div className="mt-1 h-1.5 rounded bg-slate-800">
                            <div
                              className="h-full rounded bg-gold-400"
                              style={{ width: `${Math.min(100, selectedFw.build_logs_json.memory_usage.ram_pct)}%` }}
                            />
                          </div>
                        </div>
                      </div>
                    )}
                    <div className="mt-3 text-[11px] text-slate-400">
                      Includes: {(selectedFw.build_logs_json.dependencies || []).join(", ") || "None"}
                    </div>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        onClick={() => api.downloadFirmwareArtifact(selectedFw.id, "platformio_ini")}
                        className="rounded border border-slate-700 px-2 py-1 text-[10px] text-slate-300 hover:text-white"
                      >
                        Download platformio.ini
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: DEVICE COMMS & BUSES */}
          {tab === "comms" && selectedFw && (
            <section className="panel-surface grid gap-4 rounded-2xl p-5 lg:grid-cols-12">
              <div className="space-y-3 lg:col-span-5">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
                  <Terminal className="h-4 w-4 text-electric-300" />
                  10-Protocol Communication & Bus Architecture
                </h2>
                <div className="flex flex-wrap gap-1.5">
                  {PROTOCOLS.map((pr) => {
                    const native = activeBoard?.protocols.includes(pr);
                    return (
                      <button
                        key={pr}
                        type="button"
                        onClick={() => setCommProto(pr)}
                        className={`rounded-lg border px-2.5 py-1 font-mono text-[11px] uppercase ${
                          commProto === pr
                            ? "border-gold-400 bg-gold-500/20 text-gold-200"
                            : native
                            ? "border-slate-700 bg-obsidian-950 text-slate-300"
                            : "border-slate-800 bg-obsidian-950/50 text-slate-500"
                        }`}
                      >
                        {pr}
                      </button>
                    );
                  })}
                </div>
                <div className="text-[11px] text-slate-400">
                  {activeBoard?.protocols.includes(commProto)
                    ? `Native peripheral supported on ${activeBoard.name}.`
                    : `Not native on ${activeBoard?.name || "board"} — requires external transceiver/bridge.`}
                </div>
                <input
                  value={commTarget}
                  onChange={(e) => setCommTarget(e.target.value)}
                  placeholder={commProto === "i2c" ? "0x3C (7-bit hex address)" : "Port / Address / Topic / URL"}
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 font-mono text-xs text-white"
                />
                <textarea
                  rows={3}
                  value={commPayload}
                  onChange={(e) => setCommPayload(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 p-2.5 font-mono text-xs text-white"
                />
                <button
                  type="button"
                  onClick={async () => {
                    const updated = await api.configureFirmwareComm(selectedFw.id, {
                      protocol: commProto,
                      target: commTarget,
                      payload: commPayload,
                    });
                    setSelectedFw(updated);
                  }}
                  className="rounded-xl border border-electric-500/40 bg-electric-500/20 px-4 py-2 text-xs font-semibold text-electric-200"
                >
                  Stage / Test {commProto.toUpperCase()} Channel
                </button>
              </div>
              <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-3.5 lg:col-span-7">
                <div className="mb-2 flex items-center justify-between text-xs">
                  <span className="font-semibold text-white">Communication & Bus Logs</span>
                  <span className="font-mono text-[11px] text-amber-300">
                    Status: {selectedFw.comm_config_json?.connection_status || "disconnected"}
                  </span>
                </div>
                <div className="max-h-72 space-y-2 overflow-y-auto font-mono text-[11px]">
                  {(selectedFw.comm_config_json?.logs || []).map((lg, i) => (
                    <div key={i} className="rounded-lg border border-slate-800 bg-obsidian-900 p-2 text-slate-300">
                      <span className="text-gold-300">[{lg.protocol.toUpperCase()}]</span> ({lg.status}) — {lg.message}
                    </div>
                  ))}
                  {(!selectedFw.comm_config_json?.logs || selectedFw.comm_config_json.logs.length === 0) && (
                    <div className="text-slate-500">No communication events logged yet.</div>
                  )}
                </div>
              </div>
            </section>
          )}

          {/* TAB 3: COMPANION APPS */}
          {tab === "companion" && selectedFw && (
            <section className="panel-surface space-y-4 rounded-2xl p-5">
              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                <ShieldAlert className="mr-1.5 inline h-4 w-4" />
                Generated companion apps are source scaffolds only — NEVER marked deployable until compiled & tested on target OS/browser.
              </div>
              <div className="grid gap-3 md:grid-cols-12">
                <div className="space-y-3 md:col-span-5">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Target Client Platform</label>
                    <select
                      value={compPlatform}
                      onChange={(e) => setCompPlatform(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-xs text-white"
                    >
                      <option value="web_serial_ble">Web Serial / Web BLE Console (.html)</option>
                      <option value="react_native_expo">Mobile React Native / Expo (.tsx)</option>
                      <option value="python_desktop">Python Desktop Telemetry Console (.py)</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Gadget Display Name</label>
                    <input
                      value={compDeviceName}
                      onChange={(e) => setCompDeviceName(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Included Workflows</label>
                    <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                      {COMPANION_FEATURES.map((feat) => {
                        const checked = compFeatures.includes(feat.id);
                        return (
                          <label key={feat.id} className="flex items-center gap-1.5 text-slate-300">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() =>
                                setCompFeatures((prev) =>
                                  checked ? prev.filter((x) => x !== feat.id) : [...prev, feat.id]
                                )
                              }
                            />
                            {feat.label}
                          </label>
                        );
                      })}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        const updated = await api.generateCompanionApp(selectedFw.id, {
                          app_platform: compPlatform,
                          device_name: compDeviceName,
                          features: compFeatures,
                        });
                        setSelectedFw(updated);
                      }}
                      className="rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2 text-xs font-semibold text-obsidian-950"
                    >
                      Generate Companion Scaffold
                    </button>
                    {selectedFw.companion_app_json?.code && (
                      <button
                        type="button"
                        onClick={() => api.downloadFirmwareArtifact(selectedFw.id, "companion_bundle")}
                        className="inline-flex items-center gap-1 rounded-xl border border-slate-700 px-3 py-2 text-xs text-slate-200"
                      >
                        <Download className="h-3.5 w-3.5" /> Download
                      </button>
                    )}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-3 md:col-span-7">
                  {selectedFw.companion_app_json?.code ? (
                    <>
                      <div className="mb-2 flex flex-wrap justify-between gap-2 font-mono text-[11px] text-amber-300">
                        <span>
                          {selectedFw.companion_app_json.entry_file} · Deployable: NO
                          {selectedFw.companion_app_json.syntax_checked ? " · AST Syntax Verified" : ""}
                        </span>
                        <span>{selectedFw.companion_app_json.validation_status}</span>
                      </div>
                      <pre className="max-h-72 overflow-auto font-mono text-xs text-slate-200">
                        {selectedFw.companion_app_json.code}
                      </pre>
                    </>
                  ) : (
                    <div className="text-xs text-slate-500">
                      Select target platform & features and generate a companion app scaffold.
                    </div>
                  )}
                </div>
              </div>
            </section>
          )}

          {/* TAB 4: EDGE AI / TINYML */}
          {tab === "tinyml" && selectedFw && (
            <section className="panel-surface grid gap-4 rounded-2xl p-5 lg:grid-cols-12">
              <div className="space-y-3 text-xs lg:col-span-5">
                <h2 className="text-sm font-semibold text-white">Edge AI & TinyML Architecture</h2>
                <select
                  value={mlTask}
                  onChange={(e) => setMlTask(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-white"
                >
                  <option value="sensor_classification">Sensor-Based Classification</option>
                  <option value="basic_object_detection">Basic Object Detection (ESP32-S3 / Cam)</option>
                  <option value="voice_commands">Voice Wake-Word & Commands</option>
                  <option value="gesture_recognition">IMU Gesture Recognition</option>
                  <option value="anomaly_detection">Vibration / Thermal Anomaly Detection</option>
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-slate-400">Quantization</label>
                    <select
                      value={mlQuant}
                      onChange={(e) => setMlQuant(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 text-white"
                    >
                      <option value="int8">INT8 (Recommended)</option>
                      <option value="float16">Float16</option>
                      <option value="float32">Float32</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Model Params (K)</label>
                    <input
                      type="number"
                      value={mlParamsK}
                      onChange={(e) => setMlParamsK(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Input Features</label>
                    <input
                      type="number"
                      value={mlFeatures}
                      onChange={(e) => setMlFeatures(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-slate-400">Output Classes</label>
                    <input
                      type="number"
                      value={mlClasses}
                      onChange={(e) => setMlClasses(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                  <div className="col-span-2">
                    <label className="mb-1 block text-slate-400">Sample Rate (Hz)</label>
                    <input
                      type="number"
                      value={mlSampleRate}
                      onChange={(e) => setMlSampleRate(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                  </div>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    const updated = await api.configureTinyml(selectedFw.id, {
                      task_type: mlTask,
                      quantization: mlQuant,
                      input_features: mlFeatures,
                      num_classes: mlClasses,
                      sample_rate_hz: mlSampleRate,
                      model_params_k: mlParamsK,
                    });
                    setSelectedFw(updated);
                  }}
                  className="rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2 font-semibold text-obsidian-950"
                >
                  Calculate TinyML Hardware Fit
                </button>
              </div>
              <div className="rounded-xl border border-slate-800 bg-obsidian-950 p-4 text-xs lg:col-span-7">
                {selectedFw.tinyml_config_json?.status_note ? (
                  <div className="space-y-3 font-mono">
                    <div
                      className={`font-semibold ${
                        selectedFw.tinyml_config_json.fits_on_mcu ? "text-emerald-300" : "text-rose-300"
                      }`}
                    >
                      {selectedFw.tinyml_config_json.status_note}
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-300">
                      <div>
                        RAM Needed: {selectedFw.tinyml_config_json.total_estimated_ram_kb} KB / {selectedFw.tinyml_config_json.board_sram_kb} KB SRAM
                        {selectedFw.tinyml_config_json.board_psram_kb ? ` (+${selectedFw.tinyml_config_json.board_psram_kb} KB PSRAM)` : ""}
                      </div>
                      <div>Flash Needed: {selectedFw.tinyml_config_json.total_estimated_flash_kb} KB / {selectedFw.tinyml_config_json.board_flash_kb} KB</div>
                      <div>Tensor Arena: {selectedFw.tinyml_config_json.estimated_tensor_arena_ram_kb} KB</div>
                      <div>Kernel Backend: {selectedFw.tinyml_config_json.acceleration_backend}</div>
                      <div>Est. Inference Latency: ~{selectedFw.tinyml_config_json.estimated_latency_ms} ms</div>
                    </div>
                    {selectedFw.tinyml_config_json.hardware_requirements && (
                      <div className="rounded-lg border border-slate-800 bg-obsidian-900 p-2.5 text-[11px] text-slate-300">
                        <span className="text-gold-300">Hardware Req: </span>
                        {selectedFw.tinyml_config_json.hardware_requirements}
                      </div>
                    )}
                    {selectedFw.tinyml_config_json.cpp_snippet && (
                      <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-black/50 p-2.5 text-[11px] text-electric-200">
                        {selectedFw.tinyml_config_json.cpp_snippet}
                      </pre>
                    )}
                  </div>
                ) : (
                  <div className="text-slate-500">Calculate TinyML requirements to inspect SRAM, Flash, latency, and C++ inference template.</div>
                )}
              </div>
            </section>
          )}

          {/* TAB 5: OTA & DEVICE MANAGEMENT */}
          {tab === "ota" && selectedFw && (
            <section className="panel-surface grid gap-4 rounded-2xl p-5 lg:grid-cols-12">
              <div className="space-y-4 text-xs lg:col-span-5">
                <div className="space-y-2.5">
                  <h2 className="text-sm font-semibold text-white">Signed OTA Release & Rollback Manifest</h2>
                  <input
                    value={relVersion}
                    onChange={(e) => setRelVersion(e.target.value)}
                    placeholder="1.0.0"
                    className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 font-mono text-white"
                  />
                  <input
                    value={relChangelog}
                    onChange={(e) => setRelChangelog(e.target.value)}
                    placeholder="Changelog..."
                    className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-white"
                  />
                  <input
                    value={relSecret}
                    onChange={(e) => setRelSecret(e.target.value)}
                    placeholder="HMAC OTA Signing Secret"
                    className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 font-mono text-white"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        setErrorMsg(null);
                        try {
                          const created = await api.createFirmwareRelease(selectedFw.id, {
                            version: relVersion,
                            changelog: relChangelog,
                            signing_secret: relSecret,
                          });
                          setReleases((prev) => [created, ...prev]);
                          const refreshed = await api.listFirmwareProjects(activeProject?.id);
                          const match = refreshed.items.find((x) => x.id === selectedFw.id);
                          if (match) setSelectedFw(match);
                          setStatusMsg(`Signed OTA manifest v${created.version} created (SHA-256: ${created.artifact_sha256.slice(0, 12)}...).`);
                        } catch (err) {
                          setErrorMsg(err instanceof Error ? err.message : "Failed to cut OTA release.");
                        }
                      }}
                      className="rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-4 py-2 font-semibold text-obsidian-950"
                    >
                      Create Signed OTA Manifest
                    </button>
                    <button
                      type="button"
                      onClick={() => api.downloadFirmwareArtifact(selectedFw.id, "ota_manifest")}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-700 px-3 py-2 text-slate-200"
                    >
                      <Download className="h-3.5 w-3.5" /> Export JSON
                    </button>
                  </div>
                </div>

                {/* Device Identification & Remote Config */}
                <div className="space-y-2 border-t border-slate-800 pt-3">
                  <div className="font-semibold text-white">Device Identification & Remote Config</div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      value={devId}
                      onChange={(e) => setDevId(e.target.value)}
                      placeholder="Device ID"
                      className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                    <input
                      value={devUid}
                      onChange={(e) => setDevUid(e.target.value)}
                      placeholder="Hardware UID / MAC"
                      className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    />
                    <select
                      value={devSlot}
                      onChange={(e) => setDevSlot(e.target.value)}
                      className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    >
                      <option value="ota_0">Slot: ota_0</option>
                      <option value="ota_1">Slot: ota_1</option>
                      <option value="factory">Slot: factory</option>
                    </select>
                    <select
                      value={devStatus}
                      onChange={(e) => setDevStatus(e.target.value)}
                      className="rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1.5 font-mono text-white"
                    >
                      <option value="unprovisioned">unprovisioned</option>
                      <option value="staged">staged</option>
                      <option value="online">online</option>
                      <option value="rollback_pending">rollback_pending</option>
                      <option value="offline">offline</option>
                    </select>
                  </div>
                  <textarea
                    rows={3}
                    value={devConfigText}
                    onChange={(e) => setDevConfigText(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-obsidian-950 p-2 font-mono text-[11px] text-white"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      setErrorMsg(null);
                      try {
                        const parsedCfg = JSON.parse(devConfigText);
                        const updated = await api.updateOtaDeviceConfig(selectedFw.id, {
                          device_id: devId,
                          hardware_uid: devUid,
                          current_slot: devSlot,
                          device_status: devStatus,
                          rollout_channel: devChannel,
                          device_config: parsedCfg,
                        });
                        setSelectedFw(updated);
                        setStatusMsg("Device identity & OTA configuration updated.");
                      } catch (err) {
                        setErrorMsg(err instanceof Error ? err.message : "Invalid device config JSON.");
                      }
                    }}
                    className="rounded-lg border border-electric-500/40 bg-electric-500/15 px-3 py-1.5 font-semibold text-electric-200"
                  >
                    Save Device Identity & Config
                  </button>
                </div>
              </div>

              <div className="space-y-3 rounded-xl border border-slate-800 bg-obsidian-950 p-4 text-xs lg:col-span-7">
                <div className="font-semibold text-white">Firmware Releases & HMAC Verification</div>
                {otaVerifyMsg && (
                  <div className="rounded bg-electric-500/15 p-2 font-mono text-[11px] text-electric-200">
                    {otaVerifyMsg}
                  </div>
                )}
                {releases.map((r) => (
                  <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-obsidian-900 p-2.5">
                    <div className="font-mono text-[11px]">
                      <div className="font-semibold text-gold-300">v{r.version} · {r.build_status}</div>
                      <div className="text-slate-400">SHA256: {r.artifact_sha256.slice(0, 24)}...</div>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        const res = await api.verifyOtaRelease(selectedFw.id, r.id, relSecret);
                        setOtaVerifyMsg(`Release v${r.version}: ${res.status}`);
                      }}
                      className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-[11px] text-emerald-300"
                    >
                      Verify HMAC
                    </button>
                  </div>
                ))}

                {/* Update Logs & Recovery Instructions */}
                <div className="border-t border-slate-800 pt-2">
                  <div className="mb-1 font-semibold text-slate-200">OTA Audit & Update Logs</div>
                  <div className="max-h-28 space-y-1 overflow-y-auto font-mono text-[11px]">
                    {((selectedFw.ota_manifest_json?.update_logs as Array<{ timestamp: string; message: string }>) || []).map(
                      (log, idx) => (
                        <div key={idx} className="text-slate-300">
                          <span className="text-slate-500">{log.timestamp.slice(0, 19)}</span> — {log.message}
                        </div>
                      )
                    )}
                  </div>
                </div>
                {Array.isArray(selectedFw.ota_manifest_json?.recovery_instructions) && (
                  <div className="rounded-lg border border-slate-800 bg-obsidian-900 p-2.5 text-[11px] text-slate-300">
                    <div className="mb-1 font-semibold text-amber-300">Recovery & Rollback Instructions</div>
                    <ul className="list-disc space-y-0.5 pl-4">
                      {(selectedFw.ota_manifest_json.recovery_instructions as string[]).map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </section>
          )}
        </>
      )}

      {/* TAB 6: AI CODE GEN, LOCAL DIAGNOSTICS & DEBUG */}
      {tab === "ai" && (
        <section className="panel-surface grid gap-4 rounded-2xl p-5 lg:grid-cols-12">
          <div className="space-y-3 text-xs lg:col-span-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">AI Firmware Generator & Diagnostics</h2>
              <span className="font-mono text-[10px] text-amber-300">
                {aiStatus?.configured ? "AI Ready" : "AI Key Required (Local Diagnostics Active)"}
              </span>
            </div>
            <select
              value={aiKind}
              onChange={(e) => setAiKind(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-white"
            >
              {AI_CODE_KINDS.map((k) => (
                <option key={k.id} value={k.id}>
                  {k.label}
                </option>
              ))}
            </select>
            <textarea
              rows={3}
              value={aiPrompt}
              onChange={(e) => setAiPrompt(e.target.value)}
              placeholder="Describe embedded logic, sensors, BLE/MQTT protocol, pins, or power targets..."
              className="w-full rounded-lg border border-slate-700 bg-obsidian-950 p-2.5 text-white"
            />
            <button
              type="button"
              disabled={aiBusy || !aiPrompt.trim()}
              onClick={async () => {
                setAiBusy(true);
                setErrorMsg(null);
                try {
                  const res = await api.aiGenerateFirmware({
                    project_id: activeProject?.id,
                    board_id: selectedFw?.board_id || newBoardId,
                    framework: selectedFw?.framework || newFramework,
                    target_kind: aiKind,
                    requirements: aiPrompt,
                  });
                  setAiOutput(res.generated);
                  setSuggestedFiles(res.suggested_files || []);
                } catch (err) {
                  setErrorMsg(err instanceof Error ? err.message : "AI generation unavailable.");
                } finally {
                  setAiBusy(false);
                }
              }}
              className="w-full rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-2 font-semibold text-obsidian-950 disabled:opacity-40"
            >
              Generate Embedded Code + Pinout
            </button>

            <div className="space-y-2 border-t border-slate-800 pt-3">
              <div className="font-semibold text-white">Diagnostics (Serial Logs / Compiler Errors)</div>
              <textarea
                rows={2}
                value={aiCompilerErr}
                onChange={(e) => setAiCompilerErr(e.target.value)}
                placeholder="Paste compiler error lines..."
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 p-2 font-mono text-[11px] text-white"
              />
              <textarea
                rows={2}
                value={aiSerialLogs}
                onChange={(e) => setAiSerialLogs(e.target.value)}
                placeholder="Paste serial crash / watchdog / Guru Meditation logs..."
                className="w-full rounded-lg border border-slate-700 bg-obsidian-950 p-2 font-mono text-[11px] text-white"
              />
              <div className="grid grid-cols-2 gap-2">
                {selectedFw && (
                  <button
                    type="button"
                    onClick={handleRunLocalDiagnostics}
                    className="rounded-xl border border-gold-500/40 bg-gold-500/10 px-3 py-2 font-semibold text-gold-300"
                  >
                    <Wrench className="mr-1 inline h-3.5 w-3.5" /> Local Static Check
                  </button>
                )}
                <button
                  type="button"
                  disabled={aiBusy}
                  onClick={async () => {
                    setAiBusy(true);
                    setErrorMsg(null);
                    try {
                      const res = await api.aiDebugFirmware({
                        firmware_project_id: selectedFw?.id,
                        question: "Analyze firmware architecture, pins, memory, compiler errors & serial logs.",
                        compiler_errors: aiCompilerErr,
                        serial_logs: aiSerialLogs,
                      });
                      setAiOutput(res.diagnosis);
                    } catch (err) {
                      setErrorMsg(err instanceof Error ? err.message : "AI debug unavailable.");
                    } finally {
                      setAiBusy(false);
                    }
                  }}
                  className="rounded-xl border border-electric-500/40 bg-electric-500/15 px-3 py-2 font-semibold text-electric-200"
                >
                  <Activity className="mr-1 inline h-3.5 w-3.5" /> AI Deep Debug
                </button>
              </div>
            </div>
          </div>

          <div className="space-y-3 rounded-xl border border-slate-800 bg-obsidian-950 p-4 text-xs lg:col-span-7">
            {localDiag && (
              <div className="space-y-2 rounded-xl border border-gold-500/30 bg-obsidian-900 p-3 font-mono text-[11px]">
                <div className="font-semibold text-gold-300">
                  Local Diagnostics · {localDiag.board} ({localDiag.framework})
                </div>
                <div className="text-slate-300">
                  <span className="text-electric-300">Errors: </span>
                  {localDiag.error_explanations.join(" | ")}
                </div>
                <div className="text-slate-300">
                  <span className="text-electric-300">Serial Log Analysis: </span>
                  {localDiag.serial_log_analysis.join(" | ")}
                </div>
                <div className="text-slate-300">
                  <span className="text-electric-300">Architecture & Power: </span>
                  {localDiag.architecture_review.join(" ")} ({localDiag.memory_and_power.recommendation})
                </div>
                <div className="text-slate-400">
                  Next Steps: {localDiag.suggested_debug_steps.join(" -> ")}
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-gold-300">AI Output (Code, Dependencies, Pin Map & Instructions)</div>
              {selectedFw && suggestedFiles.length > 0 && (
                <button
                  type="button"
                  onClick={handleApplySuggestedFiles}
                  className="rounded-lg bg-emerald-500/20 border border-emerald-500/40 px-2.5 py-1 text-[11px] font-semibold text-emerald-300"
                >
                  Apply {suggestedFiles.length} File(s) to Workspace
                </button>
              )}
            </div>
            <div className="max-h-96 overflow-auto text-slate-200">
              {aiOutput ? (
                <MarkdownRenderer content={aiOutput} />
              ) : (
                <div className="text-slate-500">
                  Generated code or AI diagnostic report will appear here when an AI provider key is configured. Use &quot;Local Static Check&quot; for instant offline error, pin, and architecture diagnostics.
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </div>
  );
};
