import React, { useEffect, useState } from "react";
import { Loader2, Scissors } from "lucide-react";
import { api } from "../lib/api";
import {
  normalizeVideoProject,
  saveVideoProject,
  type VideoCutProject,
} from "../lib/videoCutStudio";
import { VideoCutEditorPanel } from "./VideoCutEditorPanel";

interface InlineVideoCutStudioProps {
  workspaceId: string;
  filePath: string;
}

export const InlineVideoCutStudio: React.FC<InlineVideoCutStudioProps> = ({
  workspaceId,
  filePath,
}) => {
  const [project, setProject] = useState<VideoCutProject | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api
      .readWorkspaceFile(workspaceId, filePath)
      .then((res) => {
        if (!active) return;
        const parsed = JSON.parse(res.raw_content) as Partial<VideoCutProject>;
        const normalized = saveVideoProject(normalizeVideoProject(parsed), true);
        setProject(normalized);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load video cut project.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [workspaceId, filePath]);

  const openFullStudio = () => {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("barbarik:navigate-section", { detail: "video_studio" }));
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-pink-500/35 bg-obsidian-950/90 px-3 py-3 text-xs text-pink-200">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading interactive YouTube Cut & Paste Timeline...
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="flex items-center justify-between gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
        <span>{error || "Video timeline could not be loaded."}</span>
        <button
          type="button"
          onClick={openFullStudio}
          className="inline-flex items-center gap-1 rounded-lg bg-pink-500 px-2.5 py-1 text-[11px] font-semibold text-white"
        >
          <Scissors className="h-3 w-3" />
          Open Video Studio
        </button>
      </div>
    );
  }

  return (
    <VideoCutEditorPanel
      initialProject={project}
      compact
      onOpenFullStudio={openFullStudio}
    />
  );
};
