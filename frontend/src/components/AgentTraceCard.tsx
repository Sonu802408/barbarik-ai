import React, { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Code2,
  ExternalLink,
  FileCode2,
  Globe,
  Loader2,
  Terminal,
  Wrench,
  X,
  XCircle,
} from "lucide-react";
import { api } from "../lib/api";
import { InlineModel3DViewer } from "./InlineModel3DViewer";
import { InlinePdfViewer } from "./InlinePdfViewer";
import { InlineVideoCutStudio } from "./InlineVideoCutStudio";
import type { AgentPlanStep, AgentToolEvent, AgentTrace, WorkspaceFileEntry } from "../types";

const is3DModelPath = (filePath: string) =>
  /\.(obj|stl|glb|gltf)$/i.test(filePath.trim());

const isOutputPdfPath = (filePath: string) => {
  const clean = filePath.trim();
  return /\.pdf$/i.test(clean) && !clean.toLowerCase().startsWith("uploads/");
};

const isVideoProjectPath = (filePath: string) =>
  filePath.trim().toLowerCase() === "video_cut_project.json";

interface AgentTraceCardProps {
  trace: AgentTrace;
  liveStatus?: string;
  isStreaming?: boolean;
}

const TOOL_ICON_MAP: Record<string, React.ReactNode> = {
  web_search: <Globe className="h-3 w-3 text-sky-400" />,
  fetch_webpage: <Globe className="h-3 w-3 text-cyan-400" />,
  write_file: <FileCode2 className="h-3 w-3 text-emerald-400" />,
  edit_file: <Code2 className="h-3 w-3 text-amber-400" />,
  read_file: <FileCode2 className="h-3 w-3 text-slate-400" />,
  list_files: <FileCode2 className="h-3 w-3 text-slate-400" />,
  run_command: <Terminal className="h-3 w-3 text-violet-400" />,
};

const renderStepIcon = (status: AgentPlanStep["status"]) => {
  if (status === "done") return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />;
  if (status === "in_progress")
    return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-electric-400" />;
  if (status === "failed") return <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />;
  return <Circle className="h-3.5 w-3.5 shrink-0 text-slate-600" />;
};

export const AgentTraceCard: React.FC<AgentTraceCardProps> = ({
  trace,
  liveStatus,
  isStreaming = false,
}) => {
  const [toolsExpanded, setToolsExpanded] = useState(isStreaming);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [filesOpen, setFilesOpen] = useState(false);
  const [workspaceFiles, setWorkspaceFiles] = useState<WorkspaceFileEntry[]>([]);
  const [selectedFile, setSelectedFile] = useState<{ path: string; content: string } | null>(null);
  const [loadingFiles, setLoadingFiles] = useState(false);

  const visibleToolEvents = trace.tool_events.filter((t) => t.name !== "update_plan");
  const hasAnything =
    trace.plan.length > 0 ||
    visibleToolEvents.length > 0 ||
    trace.files_changed.length > 0 ||
    (trace.media_files?.length || 0) > 0 ||
    Boolean(liveStatus);

  if (!hasAnything) return null;

  const openLivePreview = async () => {
    try {
      let token = trace.preview_token;
      if (!token) {
        const res = await api.listWorkspaceFiles(trace.workspace_id);
        token = res.preview_token;
      }
      if (token) {
        setPreviewUrl(api.getWorkspacePreviewUrl(trace.workspace_id, token, "index.html"));
        setPreviewOpen(true);
      }
    } catch {
      // non-fatal
    }
  };

  const openFilesExplorer = async () => {
    setFilesOpen(true);
    setLoadingFiles(true);
    try {
      const res = await api.listWorkspaceFiles(trace.workspace_id);
      const filesOnly = res.entries.filter((e) => e.type === "file");
      setWorkspaceFiles(filesOnly);
      if (filesOnly.length > 0) {
        const first = await api.readWorkspaceFile(trace.workspace_id, filesOnly[0].path);
        setSelectedFile({ path: first.path, content: first.raw_content });
      }
    } finally {
      setLoadingFiles(false);
    }
  };

  const selectFile = async (path: string) => {
    try {
      const res = await api.readWorkspaceFile(trace.workspace_id, path);
      setSelectedFile({ path: res.path, content: res.raw_content });
    } catch {
      // non-fatal
    }
  };

  return (
    <div className="mb-3 space-y-2 rounded-xl border border-slate-800/90 bg-obsidian-900/70 p-3 text-xs">
      {liveStatus && isStreaming && (
        <div className="flex items-center gap-2 font-mono text-[11px] text-electric-300">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          <span>{liveStatus}</span>
        </div>
      )}

      {trace.plan.length > 0 && (
        <div className="space-y-1.5">
          <div className="font-mono text-[10px] uppercase tracking-wider text-gold-300">
            Step-by-Step Execution Plan
          </div>
          <div className="grid gap-1">
            {trace.plan.map((step, i) => (
              <div
                key={`${step.title}-${i}`}
                className="flex items-center gap-2 rounded-lg bg-obsidian-950/70 px-2.5 py-1.5"
              >
                {renderStepIcon(step.status)}
                <span
                  className={
                    step.status === "done"
                      ? "text-slate-300"
                      : step.status === "in_progress"
                        ? "font-medium text-white"
                        : "text-slate-500"
                  }
                >
                  {step.title}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {visibleToolEvents.length > 0 && (
        <div>
          <button
            type="button"
            onClick={() => setToolsExpanded((prev) => !prev)}
            className="flex items-center gap-1.5 font-mono text-[10px] text-slate-400 hover:text-slate-200"
          >
            {toolsExpanded ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
            <Wrench className="h-3 w-3 text-electric-400" />
            <span>
              Agent Actions ({visibleToolEvents.length} tool{" "}
              {visibleToolEvents.length === 1 ? "step" : "steps"})
            </span>
          </button>

          {toolsExpanded && (
            <div className="mt-1.5 space-y-1 pl-1">
              {visibleToolEvents.map((ev: AgentToolEvent, idx: number) => (
                <div
                  key={`${ev.id}-${idx}`}
                  className="flex items-center justify-between gap-2 rounded-md border border-slate-800/80 bg-obsidian-950/60 px-2.5 py-1 text-[11px]"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    {TOOL_ICON_MAP[ev.name] || <Wrench className="h-3 w-3 text-slate-400" />}
                    <span className="font-mono text-[10px] text-slate-300">{ev.name}</span>
                    <span className="truncate text-slate-400">
                      {ev.summary || "Running..."}
                    </span>
                  </div>
                  {ev.ok === false ? (
                    <XCircle className="h-3 w-3 shrink-0 text-rose-400" />
                  ) : ev.ok === true ? (
                    <CheckCircle2 className="h-3 w-3 shrink-0 text-emerald-400" />
                  ) : (
                    <Loader2 className="h-3 w-3 shrink-0 animate-spin text-electric-400" />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {(() => {
        const model3DPaths = Array.from(
          new Set([
            ...(trace.media_files || []).map((m) => m.path).filter(is3DModelPath),
            ...(trace.files_changed || []).filter(is3DModelPath),
          ])
        );
        const pdfPaths = Array.from(
          new Set([
            ...(trace.media_files || []).map((m) => m.path).filter(isOutputPdfPath),
            ...(trace.files_changed || []).filter(isOutputPdfPath),
          ])
        );
        const videoProjectPaths = Array.from(
          new Set([
            ...(trace.media_files || []).map((m) => m.path).filter(isVideoProjectPath),
            ...(trace.files_changed || []).filter(isVideoProjectPath),
          ])
        );
        const flatMedia = (trace.media_files || []).filter(
          (m) => !is3DModelPath(m.path) && !isOutputPdfPath(m.path) && !isVideoProjectPath(m.path)
        );

        return (
          <>
            {videoProjectPaths.length > 0 && !isStreaming && (
              <div className="space-y-2 pt-1">
                {videoProjectPaths.map((path) => (
                  <InlineVideoCutStudio
                    key={path}
                    workspaceId={trace.workspace_id}
                    filePath={path}
                  />
                ))}
              </div>
            )}

            {pdfPaths.length > 0 && !isStreaming && (
              <div className="space-y-2 pt-1">
                {pdfPaths.map((path) => (
                  <InlinePdfViewer
                    key={path}
                    workspaceId={trace.workspace_id}
                    filePath={path}
                    previewToken={trace.preview_token}
                  />
                ))}
              </div>
            )}

            {model3DPaths.length > 0 && !isStreaming && (
              <div className="space-y-2 pt-1">
                {model3DPaths.map((path) => (
                  <InlineModel3DViewer
                    key={path}
                    workspaceId={trace.workspace_id}
                    filePath={path}
                    previewToken={trace.preview_token}
                  />
                ))}
              </div>
            )}

            {flatMedia.length > 0 && trace.preview_token && !isStreaming && (
              <div className="grid gap-2 pt-1 sm:grid-cols-2">
                {flatMedia.map((m) => {
                  const mediaUrl = api.getWorkspacePreviewUrl(
                    trace.workspace_id,
                    trace.preview_token!,
                    m.path
                  );
                  if (m.path.toLowerCase().endsWith(".wav")) {
                    return (
                      <div
                        key={m.path}
                        className="rounded-lg border border-slate-800 bg-obsidian-950/80 p-2"
                      >
                        <p className="mb-1 truncate font-mono text-[10px] text-slate-400">{m.path}</p>
                        <audio controls src={mediaUrl} className="w-full h-8" />
                      </div>
                    );
                  }
                  return (
                    <div
                      key={m.path}
                      className="overflow-hidden rounded-lg border border-slate-800 bg-obsidian-950/80 p-2"
                    >
                      <p className="mb-1 truncate font-mono text-[10px] text-slate-400">{m.path}</p>
                      <img
                        src={mediaUrl}
                        alt={m.path}
                        className="max-h-56 w-full rounded object-contain bg-black/40"
                      />
                    </div>
                  );
                })}
              </div>
            )}
          </>
        );
      })()}

      {(trace.has_index_html || trace.files_changed.length > 0) && !isStreaming && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {trace.has_index_html && (
            <button
              type="button"
              onClick={openLivePreview}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/20 px-2.5 py-1 text-[11px] font-semibold text-emerald-300 border border-emerald-500/40 hover:bg-emerald-500/30"
            >
              <Globe className="h-3.5 w-3.5" />
              Live Website Preview
            </button>
          )}
          {trace.files_changed.length > 0 && (
            <button
              type="button"
              onClick={openFilesExplorer}
              className="inline-flex items-center gap-1.5 rounded-lg border border-electric-500/40 bg-electric-500/15 px-2.5 py-1 text-[11px] font-medium text-electric-300 hover:bg-electric-500/25"
            >
              <Code2 className="h-3.5 w-3.5" />
              View Workspace Files ({trace.files_changed.length})
            </button>
          )}
        </div>
      )}

      {/* Interactive Website Preview Modal */}
      {previewOpen && previewUrl && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <div className="flex h-[85vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-obsidian-950 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <Globe className="h-4 w-4 text-emerald-400" />
                <span className="text-xs font-semibold text-white">
                  BARBARIK AI — Live Website Preview
                </span>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={previewUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                >
                  <ExternalLink className="h-3 w-3" />
                  Open in New Tab
                </a>
                <button
                  type="button"
                  onClick={() => setPreviewOpen(false)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
            <iframe
              title="Website Preview"
              src={previewUrl}
              className="h-full w-full flex-1 bg-white"
            />
          </div>
        </div>
      )}

      {/* Workspace Files Viewer Modal */}
      {filesOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
          <div className="flex h-[80vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-obsidian-950 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <Code2 className="h-4 w-4 text-electric-400" />
                <span className="text-xs font-semibold text-white">
                  Workspace Files ({trace.workspace_id})
                </span>
              </div>
              <button
                type="button"
                onClick={() => setFilesOpen(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex min-h-0 flex-1">
              <div className="w-56 shrink-0 overflow-y-auto border-r border-slate-800 p-2 space-y-1">
                {loadingFiles ? (
                  <div className="p-3 text-slate-400">Loading...</div>
                ) : (
                  workspaceFiles.map((f) => (
                    <button
                      key={f.path}
                      type="button"
                      onClick={() => selectFile(f.path)}
                      className={`w-full truncate rounded-lg px-2.5 py-1.5 text-left font-mono text-[11px] ${
                        selectedFile?.path === f.path
                          ? "bg-electric-500/20 text-electric-300"
                          : "text-slate-300 hover:bg-slate-900"
                      }`}
                    >
                      {f.path}
                    </button>
                  ))
                )}
              </div>
              <div className="min-w-0 flex-1 overflow-auto p-4">
                {selectedFile ? (
                  <pre className="whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-slate-200">
                    {selectedFile.content}
                  </pre>
                ) : (
                  <div className="text-slate-500">Select a file to inspect its code.</div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
