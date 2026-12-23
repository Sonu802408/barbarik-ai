from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.models.user import User
from app.services.video_studio_service import (
    VideoStudioService,
    extract_all_youtube_urls,
    fetch_youtube_metadata,
)

router = APIRouter(prefix="/video-studio", tags=["Video Cut Studio"])


class MetadataRequest(BaseModel):
    urls: List[str] = Field(default_factory=list, max_length=30)


class ExportScriptRequest(BaseModel):
    project: Dict[str, Any] = Field(default_factory=dict)
    platform: str = Field(default="windows", pattern="^(windows|unix)$")


@router.post("/metadata")
async def resolve_youtube_metadata(
    payload: MetadataRequest,
    _current_user: User = Depends(get_current_user),
):
    expanded: List[str] = []
    for raw in payload.urls:
        found = extract_all_youtube_urls(raw)
        if found:
            expanded.extend(found)
        elif raw.strip():
            expanded.append(raw.strip())

    items = []
    seen = set()
    for url in expanded[:30]:
        meta = await fetch_youtube_metadata(url)
        if meta["video_id"] not in seen:
            seen.add(meta["video_id"])
            items.append(meta)
    return {"items": items}


@router.post("/export-script")
async def export_cut_paste_script(
    payload: ExportScriptRequest,
    _current_user: User = Depends(get_current_user),
):
    script = VideoStudioService.build_ffmpeg_script(payload.project, platform=payload.platform)
    ext = "bat" if payload.platform == "windows" else "sh"
    return {
        "filename": f"barbarik_youtube_cut_paste.{ext}",
        "script": script,
    }
