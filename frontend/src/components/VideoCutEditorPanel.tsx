import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Copy,
  Download,
  ExternalLink,
  Film,
  Loader2,
  Maximize2,
  Pause,
  Play,
  Plus,
  Repeat,
  Scissors,
  SkipBack,
  SkipForward,
  Split,
  Trash2,
  Video,
} from "lucide-react";
import { api } from "../lib/api";
import {
  extractYoutubeUrls,
  formatTimestampLabel,
  loadSavedVideoProject,
  loadYouTubeIframeApi,
  normalizeVideoProject,
  parseTimestampInput,
  saveVideoProject,
  subscribeVideoProjectUpdates,
  type VideoCutClip,
  type VideoCutProject,
  type VideoSourceItem,
  type YTPlayerInstance,
} from "../lib/videoCutStudio";

interface VideoCutEditorPanelProps {
  initialProject?: VideoCutProject | null;
  compact?: boolean;
  onOpenFullStudio?: () => void;
  onProjectChange?: (project: VideoCutProject) => void;
}

const CLIP_COLORS = [
  "bg-electric-500/75 border-electric-400",
  "bg-pink-500/75 border-pink-400",
  "bg-emerald-500/75 border-emerald-400",
  "bg-amber-500/75 border-amber-400",
  "bg-violet-500/75 border-violet-400",
  "bg-cyan-500/75 border-cyan-400",
];

export const VideoCutEditorPanel: React.FC<VideoCutEditorPanelProps> = ({
  initialProject = null,
  compact = false,
  onOpenFullStudio,
  onProjectChange,
}) => {
  const [project, setProject] = useState<VideoCutProject>(() => {
    if (initialProject) {
      return saveVideoProject(normalizeVideoProject(initialProject), false);
    }
    return loadSavedVideoProject();
  });

  const [urlInput, setUrlInput] = useState("");
  const [addingUrls, setAddingUrls] = useState(false);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Player mode: "sequence" (plays cut & pasted timeline end-to-end) or "monitor" (preview source video & mark IN/OUT)
  const [playerMode, setPlayerMode] = useState<"sequence" | "monitor">(
    () => (project.clips.length > 0 ? "sequence" : "monitor")
  );
  const [selectedSourceIdx, setSelectedSourceIdx] = useState(0);
  const [activeClipIdx, setActiveClipIdx] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [loopSequence, setLoopSequence] = useState(false);
  const [liveTimeSec, setLiveTimeSec] = useState(0);
  const [videoDurationSec, setVideoDurationSec] = useState(0);
  const [playerError, setPlayerError] = useState<string | null>(null);
  const [exportingScript, setExportingScript] = useState(false);
  const [copiedScriptNotice, setCopiedScriptNotice] = useState(false);

  // Manual cut-and-paste composer fields (when in monitor or adding a clip manually)
  const [draftStartText, setDraftStartText] = useState("00:00");
  const [draftEndText, setDraftEndText] = useState("00:25");
  const [draftLabel, setDraftLabel] = useState("");

  const playerHostRef = useRef<HTMLDivElement | null>(null);
  const playerRef = useRef<YTPlayerInstance | null>(null);
  const loadedVideoIdRef = useRef<string | null>(null);

  // Sync refs for interval callbacks
  const projectRef = useRef(project);
  projectRef.current = project;
  const playerModeRef = useRef(playerMode);
  playerModeRef.current = playerMode;
  const activeClipIdxRef = useRef(activeClipIdx);
  activeClipIdxRef.current = activeClipIdx;
  const isPlayingRef = useRef(isPlaying);
  isPlayingRef.current = isPlaying;
  const loopRef = useRef(loopSequence);
  loopRef.current = loopSequence;
  const transitionLockRef = useRef(0);

  // Accept updated initialProject (e.g. when AI updates video_cut_project.json in chat)
  useEffect(() => {
    if (!initialProject) return;
    const norm = saveVideoProject(normalizeVideoProject(initialProject), false);
    setProject(norm);
    if (norm.clips.length > 0) {
      setPlayerMode("sequence");
      setActiveClipIdx(0);
    }
  }, [initialProject]);

  // Subscribe to updates triggered from chat or other tabs
  useEffect(() => {
    return subscribeVideoProjectUpdates((updated) => {
      setProject(updated);
      onProjectChange?.(updated);
    });
  }, [onProjectChange]);

  const commitProject = useCallback(
    (updater: (prev: VideoCutProject) => VideoCutProject) => {
      setProject((prev) => {
        const next = saveVideoProject(updater(prev), true);
        onProjectChange?.(next);
        return next;
      });
    },
    [onProjectChange]
  );

  const activeSource: VideoSourceItem | null =
    project.sources[Math.min(selectedSourceIdx, Math.max(0, project.sources.length - 1))] || null;

  const activeClip: VideoCutClip | null =
    project.clips[Math.min(activeClipIdx, Math.max(0, project.clips.length - 1))] || null;

  const activeVideoId =
    playerMode === "sequence"
      ? activeClip?.video_id || activeSource?.video_id || null
      : activeSource?.video_id || activeClip?.video_id || null;

  // Initialize YouTube IFrame Player cleanly once
  useEffect(() => {
    let mounted = true;
    if (!activeVideoId || !playerHostRef.current) return;
    if (playerRef.current) return;

    const mountTarget = playerHostRef.current;
    const startSec = playerModeRef.current === "sequence" ? activeClip?.start_sec ?? 0 : 0;

    void loadYouTubeIframeApi()
      .then((YT) => {
        if (!mounted || !mountTarget) return;
        loadedVideoIdRef.current = activeVideoId;
        playerRef.current = new YT.Player(mountTarget, {
          videoId: activeVideoId,
          width: "100%",
          height: "100%",
          playerVars: {
            autoplay: 0,
            controls: 1,
            modestbranding: 1,
            rel: 0,
            playsinline: 1,
            start: Math.floor(startSec),
          },
          events: {
            onReady: (ev) => {
              if (!mounted) return;
              const dur = ev.target.getDuration();
              if (Number.isFinite(dur) && dur > 0) setVideoDurationSec(dur);
              setPlayerError(null);
            },
            onStateChange: (ev) => {
              if (!mounted) return;
              // 1 = PLAYING, 2 = PAUSED, 0 = ENDED
              if (ev.data === 1) {
                setIsPlaying(true);
                const dur = ev.target.getDuration();
                if (Number.isFinite(dur) && dur > 0) setVideoDurationSec(dur);
              } else if (ev.data === 2) {
                setIsPlaying(false);
              } else if (ev.data === 0) {
                if (playerModeRef.current === "sequence") {
                  advanceSequenceClip();
                } else {
                  setIsPlaying(false);
                }
              }
            },
            onError: (ev) => {
              if (!mounted) return;
              const code = ev.data;
              if (code === 101 || code === 150) {
                setPlayerError(
                  "Is video ke owner ne website embed disable kar rakha hai — neeche 'Open on YouTube' se direct timestamp par dekh sakte ho, aur timeline edit/script export phir bhi kaam karega."
                );
              } else {
                setPlayerError(`YouTube player error (${code}). Link check karein ya YouTube par open karein.`);
              }
              setIsPlaying(false);
            },
          },
        });
      })
      .catch((err) => {
        if (mounted) {
          setPlayerError(err instanceof Error ? err.message : "YouTube player failed to load.");
        }
      });

    return () => {
      mounted = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeVideoId]);

  useEffect(() => {
    return () => {
      try {
        playerRef.current?.destroy();
      } catch {
        // ignore
      }
      playerRef.current = null;
      loadedVideoIdRef.current = null;
    };
  }, []);

  const loadClipOnPlayer = useCallback((clip: VideoCutClip, autoPlay: boolean) => {
    const p = playerRef.current;
    if (!p) return;
    setPlayerError(null);
    transitionLockRef.current = Date.now();
    if (loadedVideoIdRef.current === clip.video_id) {
      p.seekTo(clip.start_sec, true);
      if (autoPlay) p.playVideo();
      else p.pauseVideo();
    } else {
      loadedVideoIdRef.current = clip.video_id;
      if (autoPlay) {
        p.loadVideoById({ videoId: clip.video_id, startSeconds: clip.start_sec });
      } else {
        p.cueVideoById({ videoId: clip.video_id, startSeconds: clip.start_sec });
      }
    }
    setLiveTimeSec(clip.start_sec);
  }, []);

  const advanceSequenceClip = useCallback(() => {
    const clips = projectRef.current.clips;
    if (clips.length === 0) {
      setIsPlaying(false);
      return;
    }
    const nextIdx = activeClipIdxRef.current + 1;
    if (nextIdx < clips.length) {
      setActiveClipIdx(nextIdx);
      loadClipOnPlayer(clips[nextIdx], true);
    } else if (loopRef.current) {
      setActiveClipIdx(0);
      loadClipOnPlayer(clips[0], true);
    } else {
      playerRef.current?.pauseVideo();
      setIsPlaying(false);
      setStatusNotice("Puri cut & pasted sequence play ho chuki hai!");
    }
  }, [loadClipOnPlayer]);

  // Poll YouTube player currentTime for live scrub readout & seamless cut-point jumping!
  useEffect(() => {
    const timer = setInterval(() => {
      const p = playerRef.current;
      if (!p) return;
      try {
        const cur = p.getCurrentTime();
        if (Number.isFinite(cur)) {
          setLiveTimeSec(cur);
        }
        const dur = p.getDuration();
        if (Number.isFinite(dur) && dur > 0) {
          setVideoDurationSec(dur);
        }
        if (
          playerModeRef.current === "sequence" &&
          isPlayingRef.current &&
          Date.now() - transitionLockRef.current > 650
        ) {
          const curClip = projectRef.current.clips[activeClipIdxRef.current];
          if (curClip && cur >= curClip.end_sec - 0.15) {
            advanceSequenceClip();
          }
        }
      } catch {
        // player not ready
      }
    }, 180);
    return () => clearInterval(timer);
  }, [advanceSequenceClip]);

  const handleSelectSource = (idx: number) => {
    const src = project.sources[idx];
    if (!src) return;
    setSelectedSourceIdx(idx);
    setPlayerMode("monitor");
    setPlayerError(null);
    const p = playerRef.current;
    if (p) {
      transitionLockRef.current = Date.now();
      if (loadedVideoIdRef.current !== src.video_id) {
        loadedVideoIdRef.current = src.video_id;
        p.loadVideoById({ videoId: src.video_id, startSeconds: 0 });
      } else {
        p.seekTo(0, true);
        p.playVideo();
      }
    }
  };

  const handlePlayClip = (idx: number) => {
    const clip = project.clips[idx];
    if (!clip) return;
    setPlayerMode("sequence");
    setActiveClipIdx(idx);
    loadClipOnPlayer(clip, true);
  };

  const handleTogglePlaySequence = () => {
    const p = playerRef.current;
    if (!p) return;
    if (playerMode === "sequence" && project.clips.length > 0) {
      if (isPlaying) {
        p.pauseVideo();
        setIsPlaying(false);
      } else {
        const clip = project.clips[activeClipIdx] || project.clips[0];
        if (activeClipIdx >= project.clips.length) setActiveClipIdx(0);
        if (loadedVideoIdRef.current !== clip.video_id || liveTimeSec < clip.start_sec || liveTimeSec >= clip.end_sec - 0.3) {
          loadClipOnPlayer(clip, true);
        } else {
          p.playVideo();
        }
      }
    } else if (activeSource) {
      if (isPlaying) {
        p.pauseVideo();
      } else {
        p.playVideo();
      }
    }
  };

  const handleAddUrls = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setErrorMsg(null);
    setStatusNotice(null);
    const urls = extractYoutubeUrls(urlInput);
    if (urls.length === 0) {
      setErrorMsg("Valid YouTube link paste karein (youtube.com/watch?v=... ya youtu.be/...)");
      return;
    }
    setAddingUrls(true);
    try {
      let resolvedItems: VideoSourceItem[] = [];
      try {
        const res = await api.fetchYouTubeMetadata(urls);
        resolvedItems = res.items.map((item, i) => ({
          source_id: `src_${Date.now()}_${i}`,
          source_index: i + 1,
          ...item,
        }));
      } catch {
        resolvedItems = urls.map((u, i) => {
          const vid = extractYoutubeUrls(u)[0]?.split("v=")[1] || "";
          return {
            source_id: `src_${Date.now()}_${i}`,
            source_index: i + 1,
            video_id: vid,
            url: u,
            embed_url: `https://www.youtube.com/embed/${vid}`,
            thumbnail_url: `https://i.ytimg.com/vi/${vid}/hqdefault.jpg`,
            title: `YouTube Video (${vid})`,
            author: "YouTube",
          };
        });
      }

      commitProject((prev) => {
        const existingIds = new Set(prev.sources.map((s) => s.video_id));
        const merged = [...prev.sources];
        for (const item of resolvedItems) {
          if (item.video_id && !existingIds.has(item.video_id)) {
            existingIds.add(item.video_id);
            merged.push(item);
          }
        }
        return { ...prev, sources: merged };
      });
      setUrlInput("");
      setStatusNotice(`${resolvedItems.length} YouTube video(s) source bin mein add ho gayi.`);
      if (!activeSource) {
        setPlayerMode("monitor");
        setSelectedSourceIdx(0);
      }
    } finally {
      setAddingUrls(false);
    }
  };

  const handleManualCutAndPaste = () => {
    if (!activeSource) {
      setErrorMsg("Pehle kam se kam ek YouTube video add karein.");
      return;
    }
    const startSec = parseTimestampInput(draftStartText, 0);
    let endSec = parseTimestampInput(draftEndText, startSec + 20);
    if (endSec <= startSec) {
      endSec = startSec + 10;
    }
    const newClip: VideoCutClip = {
      clip_id: `clip_${Date.now().toString(36)}`,
      source_index: activeSource.source_index,
      video_id: activeSource.video_id,
      url: activeSource.url,
      title: activeSource.title,
      thumbnail_url: activeSource.thumbnail_url,
      label: draftLabel.trim() || `Cut #${project.clips.length + 1} (${activeSource.title.slice(0, 22)})`,
      start_sec: startSec,
      end_sec: endSec,
      duration_sec: endSec - startSec,
      order: project.clips.length + 1,
    };
    commitProject((prev) => ({
      ...prev,
      clips: [...prev.clips, newClip],
    }));
    setDraftLabel("");
    setStatusNotice(
      `Clip '${newClip.label}' (${formatTimestampLabel(startSec)} -> ${formatTimestampLabel(endSec)}) timeline mein paste ho gaya!`
    );
  };

  const handleUpdateClipField = (
    idx: number,
    patch: Partial<Pick<VideoCutClip, "start_sec" | "end_sec" | "label">>
  ) => {
    commitProject((prev) => {
      const nextClips = prev.clips.map((c, i) => {
        if (i !== idx) return c;
        const nextStart = Math.max(0, patch.start_sec ?? c.start_sec);
        const nextEnd = Math.max(nextStart + 1, patch.end_sec ?? c.end_sec);
        return {
          ...c,
          label: patch.label ?? c.label,
          start_sec: nextStart,
          end_sec: nextEnd,
        };
      });
      return { ...prev, clips: nextClips };
    });
  };

  const handleMoveClip = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= project.clips.length) return;
    commitProject((prev) => {
      const copy = [...prev.clips];
      const [moved] = copy.splice(idx, 1);
      copy.splice(target, 0, moved);
      return { ...prev, clips: copy };
    });
    if (activeClipIdx === idx) setActiveClipIdx(target);
  };

  const handleSplitClip = (idx: number) => {
    const orig = project.clips[idx];
    if (!orig || orig.duration_sec < 2) return;
    const useLiveCut =
      playerMode === "sequence" &&
      activeClipIdx === idx &&
      liveTimeSec > orig.start_sec + 1 &&
      liveTimeSec < orig.end_sec - 1;
    const splitPoint = Math.round((useLiveCut ? liveTimeSec : (orig.start_sec + orig.end_sec) / 2) * 10) / 10;
    const partA: VideoCutClip = {
      ...orig,
      clip_id: `clip_${Date.now().toString(36)}_a`,
      end_sec: splitPoint,
      label: `${orig.label} (Part 1)`,
    };
    const partB: VideoCutClip = {
      ...orig,
      clip_id: `clip_${Date.now().toString(36)}_b`,
      start_sec: splitPoint,
      label: `${orig.label} (Part 2)`,
    };
    commitProject((prev) => {
      const copy = [...prev.clips];
      copy.splice(idx, 1, partA, partB);
      return { ...prev, clips: copy };
    });
    setStatusNotice(`Clip split at ${formatTimestampLabel(splitPoint)}!`);
  };

  const handleDuplicateClip = (idx: number) => {
    const orig = project.clips[idx];
    if (!orig) return;
    const dup: VideoCutClip = {
      ...orig,
      clip_id: `clip_${Date.now().toString(36)}_dup`,
      label: `${orig.label} (Copy)`,
    };
    commitProject((prev) => {
      const copy = [...prev.clips];
      copy.splice(idx + 1, 0, dup);
      return { ...prev, clips: copy };
    });
  };

  const handleDeleteClip = (idx: number) => {
    commitProject((prev) => ({
      ...prev,
      clips: prev.clips.filter((_, i) => i !== idx),
    }));
    if (activeClipIdx >= idx && activeClipIdx > 0) {
      setActiveClipIdx((prev) => prev - 1);
    }
  };

  const handleRemoveSource = (idx: number) => {
    const target = project.sources[idx];
    if (!target) return;
    commitProject((prev) => ({
      ...prev,
      sources: prev.sources.filter((_, i) => i !== idx),
      clips: prev.clips.filter((c) => c.video_id !== target.video_id),
    }));
    if (selectedSourceIdx >= idx && selectedSourceIdx > 0) {
      setSelectedSourceIdx((prev) => prev - 1);
    }
  };

  const handleExportScript = async () => {
    if (project.clips.length === 0) return;
    setExportingScript(true);
    setErrorMsg(null);
    try {
      const res = await api.exportVideoCutScript(project as unknown as Record<string, unknown>, "windows");
      const blob = new Blob([res.script], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = res.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setCopiedScriptNotice(true);
      setTimeout(() => setCopiedScriptNotice(false), 2500);
      setStatusNotice(`Downloaded '${res.filename}' (yt-dlp + ffmpeg exact MP4 stitcher script).`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to export cut script.");
    } finally {
      setExportingScript(false);
    }
  };

  const sourceColorIndexById = useMemo(() => {
    const map: Record<string, number> = {};
    project.sources.forEach((s, idx) => {
      map[s.video_id] = idx % CLIP_COLORS.length;
    });
    return map;
  }, [project.sources]);

  return (
    <div className="space-y-3 rounded-2xl border border-slate-700/90 bg-obsidian-950/95 p-3 text-xs text-slate-200 shadow-xl">
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-pink-500/20 text-pink-300 border border-pink-500/40">
            <Scissors className="h-3.5 w-3.5" />
          </span>
          <div className="min-w-0">
            <h3 className="truncate text-xs font-bold text-white">{project.project_name}</h3>
            <p className="text-[11px] text-slate-400">
              {project.sources.length} YouTube Video(s) • {project.clips.length} Cut-Paste Clip(s) •{" "}
              <span className="font-mono text-emerald-300">
                Total {formatTimestampLabel(project.total_duration_sec)}
              </span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={handleExportScript}
            disabled={project.clips.length === 0 || exportingScript}
            title="Download Windows yt-dlp + ffmpeg script to render final merged .mp4 locally"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-900 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:border-electric-500/50 disabled:opacity-50"
          >
            {exportingScript ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : copiedScriptNotice ? (
              <Check className="h-3 w-3 text-emerald-400" />
            ) : (
              <Download className="h-3 w-3" />
            )}
            Export MP4 Script
          </button>
          {onOpenFullStudio && (
            <button
              type="button"
              onClick={onOpenFullStudio}
              className="inline-flex items-center gap-1 rounded-lg border border-pink-500/40 bg-pink-500/15 px-2.5 py-1 text-[11px] font-semibold text-pink-200 hover:bg-pink-500/25"
            >
              <Maximize2 className="h-3 w-3" />
              Full Video Studio
            </button>
          )}
        </div>
      </div>

      {/* Add Multiple YouTube URLs */}
      <form onSubmit={handleAddUrls} className="flex flex-col gap-2 sm:flex-row">
        <input
          type="text"
          value={urlInput}
          onChange={(e) => setUrlInput(e.target.value)}
          placeholder="Multiple YouTube links paste karein (space/comma se alag) — e.g. https://youtu.be/... https://youtube.com/watch?v=..."
          className="flex-1 rounded-xl border border-slate-800 bg-obsidian-900 px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:border-pink-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={addingUrls}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-pink-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-pink-400 disabled:opacity-50"
        >
          {addingUrls ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
          Add YouTube Videos
        </button>
      </form>

      {errorMsg && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-[11px] text-rose-200">
          {errorMsg}
        </div>
      )}
      {statusNotice && (
        <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-1.5 text-[11px] text-emerald-200">
          {statusNotice}
        </div>
      )}

      {/* Main Split Area: Video Player + Manual Cut-Paste Controls */}
      <div className={`grid gap-3 ${compact ? "lg:grid-cols-12" : "lg:grid-cols-12"}`}>
        {/* Left: Live Preview Player & Manual IN/OUT Marker */}
        <div className="space-y-2.5 lg:col-span-6">
          <div className="flex items-center justify-between gap-2">
            <div className="inline-flex rounded-lg border border-slate-800 bg-obsidian-900 p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => {
                  setPlayerMode("sequence");
                  if (project.clips.length > 0) loadClipOnPlayer(project.clips[0], false);
                }}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  playerMode === "sequence"
                    ? "bg-pink-500/25 text-pink-200"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Play Pasted Sequence ({project.clips.length})
              </button>
              <button
                type="button"
                onClick={() => {
                  setPlayerMode("monitor");
                  if (activeSource) handleSelectSource(selectedSourceIdx);
                }}
                className={`rounded-md px-2.5 py-1 font-medium transition ${
                  playerMode === "monitor"
                    ? "bg-electric-500/25 text-electric-200"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Source Monitor & Cut
              </button>
            </div>
            <span className="font-mono text-[11px] text-slate-300">
              {formatTimestampLabel(liveTimeSec)} / {formatTimestampLabel(videoDurationSec)}
            </span>
          </div>

          <div className="relative aspect-video w-full overflow-hidden rounded-xl border border-slate-800 bg-black">
            {activeVideoId ? (
              <div ref={playerHostRef} className="h-full w-full" />
            ) : (
              <div className="flex h-full flex-col items-center justify-center gap-2 p-4 text-center text-slate-500">
                <Film className="h-8 w-8 text-slate-600" />
                <p>Upar YouTube URLs daalein ya AI chat mein YouTube links dekar cut-paste bolein.</p>
              </div>
            )}
          </div>

          {playerError && activeVideoId && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">
              <span>{playerError}</span>
              <a
                href={`https://www.youtube.com/watch?v=${activeVideoId}&t=${Math.floor(
                  playerMode === "sequence" && activeClip ? activeClip.start_sec : liveTimeSec
                )}s`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded border border-amber-400/50 px-2 py-0.5 font-semibold text-amber-100 hover:bg-amber-500/20"
              >
                <ExternalLink className="h-3 w-3" />
                Open on YouTube
              </a>
            </div>
          )}

          {/* Transport Controls */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-obsidian-900/90 px-3 py-2">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={project.clips.length === 0}
                onClick={() => handlePlayClip(Math.max(0, activeClipIdx - 1))}
                className="rounded-lg border border-slate-700 p-1.5 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
                title="Previous Clip"
              >
                <SkipBack className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                disabled={!activeVideoId}
                onClick={handleTogglePlaySequence}
                className="inline-flex items-center gap-1.5 rounded-lg bg-pink-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-pink-400 disabled:opacity-40"
              >
                {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                {isPlaying ? "Pause" : playerMode === "sequence" ? "Play Cut-Paste" : "Play Video"}
              </button>
              <button
                type="button"
                disabled={project.clips.length === 0}
                onClick={() => handlePlayClip(Math.min(project.clips.length - 1, activeClipIdx + 1))}
                className="rounded-lg border border-slate-700 p-1.5 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
                title="Next Clip"
              >
                <SkipForward className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setLoopSequence((v) => !v)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] transition ${
                  loopSequence
                    ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-300"
                    : "border-slate-700 text-slate-400 hover:text-white"
                }`}
                title="Loop sequence"
              >
                <Repeat className="h-3 w-3" />
                Loop
              </button>
            </div>
            {playerMode === "sequence" && activeClip && (
              <span className="truncate font-mono text-[11px] text-pink-200">
                Playing #{activeClipIdx + 1}: {activeClip.label} ({formatTimestampLabel(activeClip.start_sec)} -{" "}
                {formatTimestampLabel(activeClip.end_sec)})
              </span>
            )}
          </div>

          {/* Manual Cut & Paste Controls from Live Monitor */}
          {activeSource && (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-obsidian-900/70 p-2.5">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-semibold text-electric-300">
                  Manual Cut & Paste ({`Video #${activeSource.source_index}`})
                </span>
                <span className="truncate max-w-[200px] text-slate-400">{activeSource.title}</span>
              </div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <div>
                  <label className="mb-0.5 block text-[10px] text-slate-400">Start (IN)</label>
                  <div className="flex gap-1">
                    <input
                      type="text"
                      value={draftStartText}
                      onChange={(e) => setDraftStartText(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white"
                    />
                    <button
                      type="button"
                      onClick={() => setDraftStartText(formatTimestampLabel(liveTimeSec))}
                      title="Capture current video time as Start (IN)"
                      className="shrink-0 rounded-lg border border-electric-500/40 bg-electric-500/15 px-1.5 text-[10px] font-semibold text-electric-200 hover:bg-electric-500/25"
                    >
                      IN
                    </button>
                  </div>
                </div>
                <div>
                  <label className="mb-0.5 block text-[10px] text-slate-400">End (OUT)</label>
                  <div className="flex gap-1">
                    <input
                      type="text"
                      value={draftEndText}
                      onChange={(e) => setDraftEndText(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1 font-mono text-[11px] text-white"
                    />
                    <button
                      type="button"
                      onClick={() => setDraftEndText(formatTimestampLabel(liveTimeSec))}
                      title="Capture current video time as End (OUT)"
                      className="shrink-0 rounded-lg border border-pink-500/40 bg-pink-500/15 px-1.5 text-[10px] font-semibold text-pink-200 hover:bg-pink-500/25"
                    >
                      OUT
                    </button>
                  </div>
                </div>
                <div className="col-span-2 flex items-end gap-1.5">
                  <input
                    type="text"
                    value={draftLabel}
                    onChange={(e) => setDraftLabel(e.target.value)}
                    placeholder="Clip label (optional)"
                    className="w-full rounded-lg border border-slate-700 bg-obsidian-950 px-2 py-1 text-[11px] text-white placeholder-slate-500"
                  />
                  <button
                    type="button"
                    onClick={handleManualCutAndPaste}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1.5 text-[11px] font-semibold text-obsidian-950 hover:bg-emerald-400"
                  >
                    <Scissors className="h-3 w-3" />
                    Cut & Paste
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Right: Source Videos Bin + Visual Pasted Timeline & Manual Clip Cards */}
        <div className="space-y-3 lg:col-span-6">
          {/* Source Videos */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Source Videos ({project.sources.length})
              </span>
              {project.sources.length > 0 && (
                <span className="text-[10px] text-slate-500">Click video to preview & cut</span>
              )}
            </div>
            {project.sources.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-800 px-3 py-3 text-center text-[11px] text-slate-500">
                Abhi koi YouTube video added nahi hai. Upar URL paste karein ya chat mein links bhejein.
              </div>
            ) : (
              <div className="grid max-h-36 gap-1.5 overflow-y-auto pr-1 sm:grid-cols-2">
                {project.sources.map((src, idx) => (
                  <div
                    key={src.video_id}
                    className={`flex items-center gap-2 rounded-xl border p-1.5 transition cursor-pointer ${
                      playerMode === "monitor" && selectedSourceIdx === idx
                        ? "border-electric-500/60 bg-electric-500/10"
                        : "border-slate-800 bg-obsidian-900/80 hover:border-slate-700"
                    }`}
                    onClick={() => handleSelectSource(idx)}
                  >
                    <img
                      src={src.thumbnail_url}
                      alt={src.title}
                      className="h-10 w-16 shrink-0 rounded object-cover bg-black"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[11px] font-semibold text-white">
                        #{idx + 1} {src.title}
                      </p>
                      <p className="truncate text-[10px] text-slate-400">{src.author}</p>
                    </div>
                    <button
                      type="button"
                      onClick={(ev) => {
                        ev.stopPropagation();
                        handleRemoveSource(idx);
                      }}
                      title="Remove video & its clips"
                      className="rounded p-1 text-slate-500 hover:bg-rose-500/15 hover:text-rose-300"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Visual Proportional Timeline Bar */}
          {project.clips.length > 0 && (
            <div className="space-y-1">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-semibold uppercase tracking-wider text-pink-300">
                  Pasted Master Timeline
                </span>
                <span className="font-mono text-[10px] text-slate-400">
                  {project.clips.length} clips • {formatTimestampLabel(project.total_duration_sec)}
                </span>
              </div>
              <div className="flex h-8 w-full gap-1 overflow-hidden rounded-xl border border-slate-800 bg-obsidian-900 p-1">
                {project.clips.map((clip, idx) => {
                  const pct = Math.max(8, (clip.duration_sec / Math.max(1, project.total_duration_sec)) * 100);
                  const colorCls = CLIP_COLORS[sourceColorIndexById[clip.video_id] ?? idx % CLIP_COLORS.length];
                  const isActive = playerMode === "sequence" && activeClipIdx === idx;
                  return (
                    <button
                      key={clip.clip_id}
                      type="button"
                      onClick={() => handlePlayClip(idx)}
                      style={{ width: `${pct}%` }}
                      title={`#${idx + 1} ${clip.label} (${formatTimestampLabel(clip.start_sec)} - ${formatTimestampLabel(clip.end_sec)})`}
                      className={`flex items-center justify-center truncate rounded-md border px-1.5 text-[10px] font-bold text-white transition ${colorCls} ${
                        isActive ? "ring-2 ring-white brightness-110" : "opacity-80 hover:opacity-100"
                      }`}
                    >
                      #{idx + 1} ({Math.round(clip.duration_sec)}s)
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Editable Pasted Clips List */}
          <div className="space-y-1.5">
            {project.clips.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-800 px-3 py-4 text-center text-[11px] text-slate-500">
                Koi cut clip paste nahi hua hai. Left side se Start/End mark karke <b>Cut & Paste</b> dabao ya AI ko bolo!
              </div>
            ) : (
              <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                {project.clips.map((clip, idx) => {
                  const isActive = playerMode === "sequence" && activeClipIdx === idx;
                  return (
                    <div
                      key={clip.clip_id}
                      className={`space-y-1.5 rounded-xl border p-2 transition ${
                        isActive
                          ? "border-pink-500/65 bg-pink-500/10"
                          : "border-slate-800 bg-obsidian-900/80"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex min-w-0 flex-1 items-center gap-2">
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-bold text-pink-300">
                            #{idx + 1}
                          </span>
                          <input
                            type="text"
                            value={clip.label}
                            onChange={(e) => handleUpdateClipField(idx, { label: e.target.value })}
                            className="min-w-0 flex-1 truncate rounded border border-transparent bg-transparent px-1 py-0.5 text-[11px] font-semibold text-white hover:border-slate-700 focus:border-pink-500 focus:bg-obsidian-950 focus:outline-none"
                          />
                        </div>
                        <span className="shrink-0 font-mono text-[10px] text-emerald-300">
                          {Math.round(clip.duration_sec)}s
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        {/* Start & End manual trimmers */}
                        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                          <div className="flex items-center gap-0.5">
                            <span className="text-slate-400">IN</span>
                            <button
                              type="button"
                              onClick={() => handleUpdateClipField(idx, { start_sec: clip.start_sec - 1 })}
                              className="rounded border border-slate-700 px-1 text-slate-300 hover:bg-slate-800"
                            >
                              -1s
                            </button>
                            <input
                              type="text"
                              key={`s-${clip.clip_id}-${clip.start_sec}`}
                              defaultValue={formatTimestampLabel(clip.start_sec)}
                              onBlur={(e) =>
                                handleUpdateClipField(idx, {
                                  start_sec: parseTimestampInput(e.target.value, clip.start_sec),
                                })
                              }
                              className="w-14 rounded border border-slate-700 bg-obsidian-950 px-1.5 py-0.5 text-center text-white"
                            />
                            <button
                              type="button"
                              onClick={() => handleUpdateClipField(idx, { start_sec: clip.start_sec + 1 })}
                              className="rounded border border-slate-700 px-1 text-slate-300 hover:bg-slate-800"
                            >
                              +1s
                            </button>
                          </div>

                          <div className="flex items-center gap-0.5">
                            <span className="text-slate-400">OUT</span>
                            <button
                              type="button"
                              onClick={() => handleUpdateClipField(idx, { end_sec: clip.end_sec - 1 })}
                              className="rounded border border-slate-700 px-1 text-slate-300 hover:bg-slate-800"
                            >
                              -1s
                            </button>
                            <input
                              type="text"
                              key={`e-${clip.clip_id}-${clip.end_sec}`}
                              defaultValue={formatTimestampLabel(clip.end_sec)}
                              onBlur={(e) =>
                                handleUpdateClipField(idx, {
                                  end_sec: parseTimestampInput(e.target.value, clip.end_sec),
                                })
                              }
                              className="w-14 rounded border border-slate-700 bg-obsidian-950 px-1.5 py-0.5 text-center text-white"
                            />
                            <button
                              type="button"
                              onClick={() => handleUpdateClipField(idx, { end_sec: clip.end_sec + 1 })}
                              className="rounded border border-slate-700 px-1 text-slate-300 hover:bg-slate-800"
                            >
                              +1s
                            </button>
                          </div>
                        </div>

                        {/* Clip action buttons */}
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => handlePlayClip(idx)}
                            title="Play this clip"
                            className="rounded border border-pink-500/40 bg-pink-500/15 p-1 text-pink-200 hover:bg-pink-500/30"
                          >
                            <Play className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleSplitClip(idx)}
                            title="Split clip into 2 halves"
                            className="rounded border border-slate-700 p-1 text-slate-300 hover:bg-slate-800"
                          >
                            <Split className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDuplicateClip(idx)}
                            title="Duplicate & paste clip"
                            className="rounded border border-slate-700 p-1 text-slate-300 hover:bg-slate-800"
                          >
                            <Copy className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            disabled={idx === 0}
                            onClick={() => handleMoveClip(idx, -1)}
                            title="Move earlier"
                            className="rounded border border-slate-700 p-1 text-slate-300 hover:bg-slate-800 disabled:opacity-30"
                          >
                            <ArrowLeft className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            disabled={idx === project.clips.length - 1}
                            onClick={() => handleMoveClip(idx, 1)}
                            title="Move later"
                            className="rounded border border-slate-700 p-1 text-slate-300 hover:bg-slate-800 disabled:opacity-30"
                          >
                            <ArrowRight className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteClip(idx)}
                            title="Delete clip"
                            className="rounded border border-rose-500/35 p-1 text-rose-300 hover:bg-rose-500/20"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Footer Tip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2 text-[11px] text-slate-400">
        <span className="inline-flex items-center gap-1.5">
          <Video className="h-3.5 w-3.5 text-pink-400" />
          AI voice/chat se bolo ya screen par manually Start/End trim, split, duplicate aur reorder karo.
        </span>
        {project.clips.length > 0 && (
          <button
            type="button"
            onClick={() => {
              commitProject(() => normalizeVideoProject(null));
              setStatusNotice("Timeline clear ho gaya.");
            }}
            className="text-[11px] text-slate-400 hover:text-rose-300"
          >
            Clear Timeline
          </button>
        )}
      </div>
    </div>
  );
};
