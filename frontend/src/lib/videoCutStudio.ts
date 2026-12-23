export interface VideoSourceItem {
  source_id: string;
  source_index: number;
  video_id: string;
  url: string;
  embed_url: string;
  thumbnail_url: string;
  title: string;
  author: string;
}

export interface VideoCutClip {
  clip_id: string;
  source_index: number;
  video_id: string;
  url: string;
  title: string;
  thumbnail_url: string;
  label: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  order: number;
}

export interface VideoCutProject {
  project_name: string;
  sources: VideoSourceItem[];
  clips: VideoCutClip[];
  total_duration_sec: number;
  updated_at: string;
}

const VIDEO_STUDIO_STORAGE_KEY = "barbarik_video_cut_project";
const VIDEO_PROJECT_EVENT = "barbarik:video-cut-project-updated";

const YT_ID_RE =
  /(?:youtube\.com\/watch\?.*?v=|youtu\.be\/|youtube\.com\/shorts\/|youtube\.com\/live\/|youtube\.com\/embed\/)([A-Za-z0-9_-]{11})/i;
const RAW_YT_ID_RE = /^[A-Za-z0-9_-]{11}$/;

export function parseYoutubeId(raw: string): string | null {
  const clean = (raw || "").trim();
  if (!clean) return null;
  const m = clean.match(YT_ID_RE);
  if (m) return m[1];
  if (RAW_YT_ID_RE.test(clean)) return clean;
  return null;
}

export function extractYoutubeUrls(rawText: string): string[] {
  const tokens = (rawText || "").split(/[\s,;]+/);
  const urls: string[] = [];
  const seen = new Set<string>();
  for (const tok of tokens) {
    const clean = tok.trim().replace(/^["'(<]+|[)"'>]+$/g, "");
    const vid = parseYoutubeId(clean);
    if (vid && !seen.has(vid)) {
      seen.add(vid);
      urls.push(`https://www.youtube.com/watch?v=${vid}`);
    }
  }
  return urls;
}

export function parseTimestampInput(value: string | number, fallback = 0): number {
  if (typeof value === "number" && Number.isFinite(value)) return Math.max(0, value);
  const text = String(value || "").trim().toLowerCase().replace(/s$/, "");
  if (!text) return fallback;
  if (text.includes(":")) {
    const parts = text.split(":").map((p) => Number(p.trim()));
    if (parts.some((n) => !Number.isFinite(n))) return fallback;
    if (parts.length === 2) return Math.max(0, parts[0] * 60 + parts[1]);
    if (parts.length === 3) return Math.max(0, parts[0] * 3600 + parts[1] * 60 + parts[2]);
  }
  const num = Number(text);
  return Number.isFinite(num) ? Math.max(0, num) : fallback;
}

export function formatTimestampLabel(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function normalizeVideoProject(raw?: Partial<VideoCutProject> | null): VideoCutProject {
  const sources = (raw?.sources || []).map((s, idx) => ({
    ...s,
    source_index: idx + 1,
  }));
  let total = 0;
  const clips = (raw?.clips || []).map((c, idx) => {
    const start = Math.max(0, Number(c.start_sec) || 0);
    const end = Math.max(start + 1, Number(c.end_sec) || start + 15);
    const dur = Math.round((end - start) * 100) / 100;
    total += dur;
    return {
      ...c,
      start_sec: Math.round(start * 100) / 100,
      end_sec: Math.round(end * 100) / 100,
      duration_sec: dur,
      order: idx + 1,
    };
  });
  return {
    project_name: raw?.project_name || "YouTube Cut & Paste Timeline",
    sources,
    clips,
    total_duration_sec: Math.round(total * 100) / 100,
    updated_at: raw?.updated_at || new Date().toISOString(),
  };
}

export function loadSavedVideoProject(): VideoCutProject {
  try {
    const raw = localStorage.getItem(VIDEO_STUDIO_STORAGE_KEY);
    if (!raw) return normalizeVideoProject(null);
    return normalizeVideoProject(JSON.parse(raw) as Partial<VideoCutProject>);
  } catch {
    return normalizeVideoProject(null);
  }
}

export function saveVideoProject(project: VideoCutProject, broadcast = true): VideoCutProject {
  const normalized = normalizeVideoProject({
    ...project,
    updated_at: new Date().toISOString(),
  });
  try {
    localStorage.setItem(VIDEO_STUDIO_STORAGE_KEY, JSON.stringify(normalized));
  } catch {
    // non-fatal
  }
  if (broadcast && typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent<VideoCutProject>(VIDEO_PROJECT_EVENT, { detail: normalized }));
  }
  return normalized;
}

export function subscribeVideoProjectUpdates(cb: (project: VideoCutProject) => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = (ev: Event) => {
    const custom = ev as CustomEvent<VideoCutProject>;
    if (custom.detail) cb(custom.detail);
  };
  window.addEventListener(VIDEO_PROJECT_EVENT, handler);
  return () => window.removeEventListener(VIDEO_PROJECT_EVENT, handler);
}

// --- YouTube IFrame API Singleton Loader ---

export interface YTPlayerInstance {
  loadVideoById: (opts: { videoId: string; startSeconds?: number; endSeconds?: number }) => void;
  cueVideoById: (opts: { videoId: string; startSeconds?: number; endSeconds?: number }) => void;
  seekTo: (seconds: number, allowSeekAhead?: boolean) => void;
  playVideo: () => void;
  pauseVideo: () => void;
  stopVideo: () => void;
  getCurrentTime: () => number;
  getDuration: () => number;
  getPlayerState: () => number;
  destroy: () => void;
}

export interface YTNamespace {
  Player: new (
    el: HTMLElement | string,
    options: {
      videoId?: string;
      width?: string | number;
      height?: string | number;
      playerVars?: Record<string, string | number>;
      events?: {
        onReady?: (e: { target: YTPlayerInstance }) => void;
        onStateChange?: (e: { data: number; target: YTPlayerInstance }) => void;
        onError?: (e: { data: number }) => void;
      };
    }
  ) => YTPlayerInstance;
  PlayerState?: {
    ENDED: number;
    PLAYING: number;
    PAUSED: number;
    BUFFERING: number;
    CUED: number;
  };
}

let ytApiPromise: Promise<YTNamespace> | null = null;

export function loadYouTubeIframeApi(): Promise<YTNamespace> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Browser required for YouTube player"));
  }
  const win = window as unknown as {
    YT?: YTNamespace;
    onYouTubeIframeAPIReady?: () => void;
  };
  if (win.YT && win.YT.Player) {
    return Promise.resolve(win.YT);
  }
  if (ytApiPromise) return ytApiPromise;

  ytApiPromise = new Promise<YTNamespace>((resolve, reject) => {
    const prevReady = win.onYouTubeIframeAPIReady;
    win.onYouTubeIframeAPIReady = () => {
      prevReady?.();
      if (win.YT && win.YT.Player) {
        resolve(win.YT);
      } else {
        reject(new Error("YouTube IFrame API failed to initialize"));
      }
    };
    const existing = document.querySelector('script[src="https://www.youtube.com/iframe_api"]');
    if (!existing) {
      const tag = document.createElement("script");
      tag.src = "https://www.youtube.com/iframe_api";
      tag.async = true;
      tag.onerror = () => reject(new Error("Failed to load YouTube IFrame API"));
      document.head.appendChild(tag);
    }
  });
  return ytApiPromise;
}
