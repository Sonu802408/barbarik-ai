import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.core.exceptions import BarbarikError
from app.services.workspace_service import WorkspaceService

_YT_PATTERNS = [
    re.compile(r"(?:youtube\.com/watch\?.*?v=|youtu\.be/|youtube\.com/shorts/|youtube\.com/live/|youtube\.com/embed/)([A-Za-z0-9_-]{11})", re.IGNORECASE),
    re.compile(r"^([A-Za-z0-9_-]{11})$"),
]


def extract_youtube_id(raw: str) -> str:
    cleaned = (raw or "").strip()
    if not cleaned:
        raise BarbarikError("Empty YouTube URL or video ID.", code="INVALID_YOUTUBE_URL", status_code=400)
    for pat in _YT_PATTERNS:
        m = pat.search(cleaned)
        if m:
            return m.group(1)
    raise BarbarikError(
        f"Invalid YouTube URL or video ID: '{cleaned}'. Please provide a valid youtube.com or youtu.be link.",
        code="INVALID_YOUTUBE_URL",
        status_code=400,
    )


def extract_all_youtube_urls(raw_text: str) -> List[str]:
    found: List[str] = []
    seen_ids: set[str] = set()
    tokens = re.split(r"[\s,;]+", raw_text or "")
    for tok in tokens:
        tok = tok.strip().strip("\"'()<>")
        if not tok:
            continue
        try:
            vid = extract_youtube_id(tok)
        except BarbarikError:
            continue
        if vid not in seen_ids:
            seen_ids.add(vid)
            found.append(f"https://www.youtube.com/watch?v={vid}")
    return found


def parse_timestamp(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return float(default)
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    text = str(value).strip().lower()
    if not text:
        return float(default)
    text = text.rstrip("s").strip()
    if ":" in text:
        parts = [p.strip() for p in text.split(":") if p.strip()]
        try:
            nums = [float(p) for p in parts]
        except ValueError as exc:
            raise BarbarikError(f"Invalid timestamp '{value}'", code="INVALID_TIMESTAMP", status_code=400) from exc
        if len(nums) == 2:
            return max(0.0, nums[0] * 60.0 + nums[1])
        if len(nums) == 3:
            return max(0.0, nums[0] * 3600.0 + nums[1] * 60.0 + nums[2])
    try:
        return max(0.0, float(text))
    except ValueError as exc:
        raise BarbarikError(f"Invalid timestamp '{value}'", code="INVALID_TIMESTAMP", status_code=400) from exc


def format_timestamp(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


async def fetch_youtube_metadata(url_or_id: str) -> Dict[str, Any]:
    vid = extract_youtube_id(url_or_id)
    canonical_url = f"https://www.youtube.com/watch?v={vid}"
    result: Dict[str, Any] = {
        "video_id": vid,
        "url": canonical_url,
        "embed_url": f"https://www.youtube.com/embed/{vid}",
        "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
        "title": f"YouTube Video ({vid})",
        "author": "YouTube",
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://www.youtube.com/oembed",
                params={"url": canonical_url, "format": "json"},
            )
            if resp.status_code == 200:
                payload = resp.json()
                if payload.get("title"):
                    result["title"] = str(payload["title"])[:160]
                if payload.get("author_name"):
                    result["author"] = str(payload["author_name"])[:80]
                if payload.get("thumbnail_url"):
                    result["thumbnail_url"] = str(payload["thumbnail_url"])
    except Exception:
        pass
    return result


class VideoStudioService:
    """Manages multi-YouTube cut-and-paste timelines synced between AI chat and manual screen editor."""

    PROJECT_FILENAME = "video_cut_project.json"

    @staticmethod
    def _project_path(user_id: str, workspace_id: str) -> Path:
        root = WorkspaceService.get_workspace_root(user_id, workspace_id)
        return root / VideoStudioService.PROJECT_FILENAME

    @staticmethod
    def _load_project(user_id: str, workspace_id: str) -> Dict[str, Any]:
        p = VideoStudioService._project_path(user_id, workspace_id)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("project_name", "YouTube Cut & Paste Timeline")
                    data.setdefault("sources", [])
                    data.setdefault("clips", [])
                    return data
            except Exception:
                pass
        return {
            "project_name": "YouTube Cut & Paste Timeline",
            "sources": [],
            "clips": [],
            "total_duration_sec": 0.0,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def _save_project(user_id: str, workspace_id: str, project: Dict[str, Any]) -> Dict[str, Any]:
        total = 0.0
        for idx, clip in enumerate(project.get("clips") or [], start=1):
            start_s = max(0.0, float(clip.get("start_sec") or 0.0))
            end_s = max(start_s + 1.0, float(clip.get("end_sec") or (start_s + 15.0)))
            clip["start_sec"] = round(start_s, 2)
            clip["end_sec"] = round(end_s, 2)
            clip["duration_sec"] = round(end_s - start_s, 2)
            clip["order"] = idx
            total += clip["duration_sec"]

        project["total_duration_sec"] = round(total, 2)
        project["updated_at"] = datetime.now(timezone.utc).isoformat()
        raw = json.dumps(project, ensure_ascii=False, indent=2)
        WorkspaceService.write_file(user_id, workspace_id, VideoStudioService.PROJECT_FILENAME, raw)
        return project

    @staticmethod
    async def _ensure_source(
        project: Dict[str, Any],
        raw_ref: str,
    ) -> Dict[str, Any]:
        sources: List[Dict[str, Any]] = project.setdefault("sources", [])
        vid = extract_youtube_id(raw_ref)
        for src in sources:
            if src.get("video_id") == vid:
                return src
        meta = await fetch_youtube_metadata(vid)
        src_entry = {
            "source_id": f"src_{len(sources) + 1}_{vid[:4]}",
            "source_index": len(sources) + 1,
            **meta,
        }
        sources.append(src_entry)
        return src_entry

    @staticmethod
    def _resolve_source_ref(project: Dict[str, Any], ref: Any) -> Optional[Dict[str, Any]]:
        sources: List[Dict[str, Any]] = project.get("sources") or []
        if not sources:
            return None
        if isinstance(ref, int):
            if 1 <= ref <= len(sources):
                return sources[ref - 1]
        text = str(ref or "").strip()
        if not text:
            return sources[0]
        m = re.match(r"^(?:video|vid|v|source|#)?\s*(\d+)$", text, re.IGNORECASE)
        if m:
            idx = int(m.group(1))
            if 1 <= idx <= len(sources):
                return sources[idx - 1]
        try:
            vid = extract_youtube_id(text)
            for src in sources:
                if src.get("video_id") == vid:
                    return src
        except BarbarikError:
            pass
        lowered = text.lower()
        for src in sources:
            if lowered in str(src.get("title") or "").lower():
                return src
        return None

    @staticmethod
    async def apply_action(
        user_id: str,
        workspace_id: str,
        action: str,
        project_name: Optional[str] = None,
        video_urls: Optional[List[str]] = None,
        clips: Optional[List[Dict[str, Any]]] = None,
        replace: bool = False,
        clip_index: Optional[int] = None,
        clip_id: Optional[str] = None,
        start: Any = None,
        end: Any = None,
        label: Optional[str] = None,
        split_at: Any = None,
        order: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        act = (action or "get_project").strip().lower()
        project = VideoStudioService._load_project(user_id, workspace_id)

        if act == "clear":
            project = {
                "project_name": project_name or "YouTube Cut & Paste Timeline",
                "sources": [],
                "clips": [],
            }
            saved = VideoStudioService._save_project(user_id, workspace_id, project)
            return {
                "path": VideoStudioService.PROJECT_FILENAME,
                "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
                "project": saved,
            }

        if project_name and project_name.strip():
            project["project_name"] = project_name.strip()[:120]

        if act in {"set_project", "create"} and replace:
            project["sources"] = []
            project["clips"] = []

        # 1. Add any provided YouTube URLs
        for raw_u in (video_urls or []):
            for extracted in extract_all_youtube_urls(str(raw_u)) or [str(raw_u)]:
                await VideoStudioService._ensure_source(project, extracted)

        # Normalize source_index numbering
        for i, src in enumerate(project.get("sources") or [], start=1):
            src["source_index"] = i

        # 2. Perform clip action
        if act in {"set_project", "create", "cut_and_paste", "add_clips"}:
            if (act in {"set_project", "create"} or replace) and clips is not None:
                project["clips"] = []
            for raw_clip in (clips or []):
                if not isinstance(raw_clip, dict):
                    continue
                src_ref = (
                    raw_clip.get("video_url")
                    or raw_clip.get("url")
                    or raw_clip.get("video_id")
                    or raw_clip.get("source")
                    or raw_clip.get("video_index")
                )
                src = VideoStudioService._resolve_source_ref(project, src_ref)
                if src is None and src_ref:
                    try:
                        src = await VideoStudioService._ensure_source(project, str(src_ref))
                    except BarbarikError:
                        src = None
                if src is None and project.get("sources"):
                    src = project["sources"][0]
                if src is None:
                    raise BarbarikError(
                        "Provide at least one YouTube URL before adding cut clips.",
                        code="NO_SOURCE_VIDEO",
                        status_code=400,
                    )

                start_sec = parse_timestamp(raw_clip.get("start") or raw_clip.get("start_sec"), default=0.0)
                raw_end = raw_clip.get("end") if raw_clip.get("end") is not None else raw_clip.get("end_sec")
                end_sec = parse_timestamp(raw_end, default=start_sec + 20.0)
                if end_sec <= start_sec:
                    end_sec = start_sec + 15.0

                clip_entry = {
                    "clip_id": f"clip_{uuid.uuid4().hex[:8]}",
                    "source_index": src.get("source_index", 1),
                    "video_id": src["video_id"],
                    "url": src["url"],
                    "title": src["title"],
                    "thumbnail_url": src["thumbnail_url"],
                    "label": str(raw_clip.get("label") or f"Clip {len(project['clips']) + 1}")[:80],
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                }
                project.setdefault("clips", []).append(clip_entry)

        elif act == "update_clip":
            target_idx = VideoStudioService._find_clip_idx(project, clip_index, clip_id)
            target = project["clips"][target_idx]
            if start is not None:
                target["start_sec"] = parse_timestamp(start, default=target["start_sec"])
            if end is not None:
                target["end_sec"] = parse_timestamp(end, default=target["end_sec"])
            if target["end_sec"] <= target["start_sec"]:
                target["end_sec"] = target["start_sec"] + 5.0
            if label:
                target["label"] = str(label).strip()[:80]

        elif act == "remove_clip":
            target_idx = VideoStudioService._find_clip_idx(project, clip_index, clip_id)
            project["clips"].pop(target_idx)

        elif act == "split_clip":
            target_idx = VideoStudioService._find_clip_idx(project, clip_index, clip_id)
            orig = project["clips"][target_idx]
            s_sec = float(orig["start_sec"])
            e_sec = float(orig["end_sec"])
            mid_sec = parse_timestamp(split_at, default=(s_sec + e_sec) / 2.0)
            if mid_sec <= s_sec + 1.0 or mid_sec >= e_sec - 1.0:
                mid_sec = round((s_sec + e_sec) / 2.0, 2)
            part1 = {**orig, "clip_id": f"clip_{uuid.uuid4().hex[:8]}", "end_sec": mid_sec, "label": f"{orig['label']} (A)"}
            part2 = {**orig, "clip_id": f"clip_{uuid.uuid4().hex[:8]}", "start_sec": mid_sec, "label": f"{orig['label']} (B)"}
            project["clips"][target_idx : target_idx + 1] = [part1, part2]

        elif act == "reorder_clips":
            existing = project.get("clips") or []
            if order and len(order) == len(existing):
                reordered: List[Dict[str, Any]] = []
                for one_based in order:
                    idx0 = int(one_based) - 1
                    if 0 <= idx0 < len(existing):
                        reordered.append(existing[idx0])
                if len(reordered) == len(existing):
                    project["clips"] = reordered

        saved = VideoStudioService._save_project(user_id, workspace_id, project)
        return {
            "path": VideoStudioService.PROJECT_FILENAME,
            "preview_token": WorkspaceService.create_preview_token(user_id, workspace_id),
            "sources_count": len(saved["sources"]),
            "clips_count": len(saved["clips"]),
            "total_duration_sec": saved["total_duration_sec"],
            "total_duration_label": format_timestamp(saved["total_duration_sec"]),
            "project": saved,
        }

    @staticmethod
    def _find_clip_idx(project: Dict[str, Any], clip_index: Optional[int], clip_id: Optional[str]) -> int:
        clips = project.get("clips") or []
        if clip_id:
            for i, c in enumerate(clips):
                if c.get("clip_id") == clip_id:
                    return i
        if clip_index is not None:
            idx0 = int(clip_index) - 1
            if 0 <= idx0 < len(clips):
                return idx0
        raise BarbarikError("Target clip not found in timeline.", code="CLIP_NOT_FOUND", status_code=404)

    @staticmethod
    def build_ffmpeg_script(project: Dict[str, Any], platform: str = "windows") -> str:
        clips = project.get("clips") or []
        unique_videos: Dict[str, str] = {}
        for c in clips:
            vid = str(c.get("video_id") or "")
            if vid and vid not in unique_videos:
                unique_videos[vid] = str(c.get("url") or f"https://www.youtube.com/watch?v={vid}")

        if platform == "windows":
            lines = [
                "@echo off",
                "setlocal",
                "REM BARBARIK AI — YouTube Cut & Paste Export Script (requires yt-dlp and ffmpeg)",
                "mkdir barbarik_clips 2>nul",
            ]
            for vid, url in unique_videos.items():
                lines.append(
                    f'yt-dlp -f "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b" --merge-output-format mp4 -o "barbarik_clips\\src_{vid}.mp4" "{url}"'
                )
            concat_lines: List[str] = []
            for idx, c in enumerate(clips, start=1):
                vid = c["video_id"]
                s_ts = format_timestamp(float(c.get("start_sec") or 0))
                dur = max(1.0, float(c.get("end_sec") or 10) - float(c.get("start_sec") or 0))
                out_part = f"barbarik_clips\\part_{idx:02d}.mp4"
                lines.append(
                    f'ffmpeg -y -ss {s_ts} -i "barbarik_clips\\src_{vid}.mp4" -t {dur:.2f} -c:v libx264 -c:a aac -preset veryfast "{out_part}"'
                )
                concat_lines.append(f"file 'part_{idx:02d}.mp4'")
            lines.append("(")
            for cl in concat_lines:
                lines.append(f"echo {cl}")
            lines.append(") > barbarik_clips\\concat.txt")
            lines.append(
                'ffmpeg -y -f concat -safe 0 -i "barbarik_clips\\concat.txt" -c copy "barbarik_cut_paste_final.mp4"'
            )
            lines.append('echo Done! Output saved to barbarik_cut_paste_final.mp4')
            lines.append("pause")
            return "\r\n".join(lines)

        lines = [
            "#!/usr/bin/env bash",
            "set -euo pipefail",
            "# BARBARIK AI — YouTube Cut & Paste Export Script (requires yt-dlp and ffmpeg)",
            "mkdir -p barbarik_clips",
        ]
        for vid, url in unique_videos.items():
            lines.append(
                f'yt-dlp -f "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b" --merge-output-format mp4 -o "barbarik_clips/src_{vid}.mp4" "{url}"'
            )
        lines.append(": > barbarik_clips/concat.txt")
        for idx, c in enumerate(clips, start=1):
            vid = c["video_id"]
            s_ts = format_timestamp(float(c.get("start_sec") or 0))
            dur = max(1.0, float(c.get("end_sec") or 10) - float(c.get("start_sec") or 0))
            lines.append(
                f'ffmpeg -y -ss {s_ts} -i "barbarik_clips/src_{vid}.mp4" -t {dur:.2f} -c:v libx264 -c:a aac -preset veryfast "barbarik_clips/part_{idx:02d}.mp4"'
            )
            lines.append(f"echo \"file 'part_{idx:02d}.mp4'\" >> barbarik_clips/concat.txt")
        lines.append(
            'ffmpeg -y -f concat -safe 0 -i "barbarik_clips/concat.txt" -c copy "barbarik_cut_paste_final.mp4"'
        )
        lines.append('echo "Done: barbarik_cut_paste_final.mp4"')
        return "\n".join(lines)
