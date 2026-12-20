import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Download,
  ExternalLink,
  FileText,
  Loader2,
  Maximize2,
  Minimize2,
  Printer,
} from "lucide-react";
import { api } from "../lib/api";

interface InlinePdfViewerProps {
  workspaceId: string;
  filePath: string;
  previewToken?: string | null;
}

export const InlinePdfViewer: React.FC<InlinePdfViewerProps> = ({
  workspaceId,
  filePath,
  previewToken,
}) => {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const iframeRef = useRef<HTMLIFrameElement | null>(null);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    const loadPdf = async () => {
      setLoading(true);
      setError(null);
      try {
        const buf = await api.fetchWorkspaceAssetBuffer(workspaceId, filePath, previewToken);
        const blob = new Blob([buf], { type: "application/pdf" });
        objectUrl = URL.createObjectURL(blob);
        if (active) {
          setBlobUrl(objectUrl);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load PDF preview");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    void loadPdf();
    return () => {
      active = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [workspaceId, filePath, previewToken]);

  const fileName = useMemo(() => filePath.split("/").pop() || filePath, [filePath]);

  const handleDownload = () => {
    if (!blobUrl) return;
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = fileName;
    a.click();
  };

  const handlePrint = () => {
    if (!blobUrl) return;
    try {
      const win = iframeRef.current?.contentWindow;
      if (win) {
        win.focus();
        win.print();
        return;
      }
    } catch {
      // Fallback below
    }
    window.open(blobUrl, "_blank", "noopener,noreferrer");
  };

  const renderViewer = (heightClass: string) => (
    <div className={`relative w-full bg-slate-900 ${heightClass}`}>
      {loading && (
        <div className="flex h-full items-center justify-center gap-2 text-xs text-electric-300">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Loading print-ready PDF preview...</span>
        </div>
      )}
      {!loading && error && (
        <div className="flex h-full items-center justify-center px-4 text-center text-xs text-rose-300">
          PDF Preview error: {error}
        </div>
      )}
      {!loading && !error && blobUrl && (
        <iframe
          ref={iframeRef}
          title={fileName}
          src={blobUrl}
          className="h-full w-full bg-white"
        />
      )}
    </div>
  );

  return (
    <>
      <div className="overflow-hidden rounded-xl border border-gold-500/40 bg-obsidian-950/95">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-3 py-2">
          <div className="flex min-w-0 items-center gap-2">
            <FileText className="h-3.5 w-3.5 shrink-0 text-gold-300" />
            <span className="truncate font-mono text-[11px] font-medium text-gold-100">
              {fileName}
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={handlePrint}
              disabled={!blobUrl}
              className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2 py-1 text-[10px] font-semibold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-40"
            >
              <Printer className="h-3 w-3" />
              Print
            </button>
            <button
              type="button"
              onClick={handleDownload}
              disabled={!blobUrl}
              className="inline-flex items-center gap-1 rounded-md border border-gold-500/40 bg-gold-500/15 px-2 py-1 text-[10px] font-semibold text-gold-200 hover:bg-gold-500/25 disabled:opacity-40"
            >
              <Download className="h-3 w-3" />
              Download
            </button>
            {blobUrl && (
              <a
                href={blobUrl}
                target="_blank"
                rel="noreferrer"
                title="Open PDF in New Tab"
                className="rounded-md border border-slate-800 p-1 text-slate-300 hover:text-white"
              >
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
            <button
              type="button"
              onClick={() => setExpanded(true)}
              title="Expand PDF Preview"
              className="rounded-md border border-slate-800 p-1 text-slate-300 hover:text-white"
            >
              <Maximize2 className="h-3 w-3" />
            </button>
          </div>
        </div>
        {renderViewer("h-[420px]")}
      </div>

      {expanded && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
          <div className="flex h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-obsidian-950 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-gold-300" />
                <span className="font-mono text-xs font-semibold text-white">{filePath}</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handlePrint}
                  disabled={!blobUrl}
                  className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-[11px] text-emerald-200 hover:bg-emerald-500/25"
                >
                  <Printer className="h-3 w-3" />
                  Print
                </button>
                <button
                  type="button"
                  onClick={handleDownload}
                  disabled={!blobUrl}
                  className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/15 px-2.5 py-1 text-[11px] text-gold-200 hover:bg-gold-500/25"
                >
                  <Download className="h-3 w-3" />
                  Download
                </button>
                <button
                  type="button"
                  onClick={() => setExpanded(false)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  <Minimize2 className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div className="flex-1">{renderViewer("h-full")}</div>
          </div>
        </div>
      )}
    </>
  );
};
