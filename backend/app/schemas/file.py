from datetime import datetime
from typing import Any, Dict, List

from pydantic import BaseModel, ConfigDict


class ProjectFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    uploaded_by: str
    original_filename: str
    storage_backend: str
    category: str
    content_type: str
    size_bytes: int
    sha256: str
    metadata_json: Dict[str, Any]
    created_at: datetime


class ProjectFileListResponse(BaseModel):
    items: List[ProjectFileOut]
    total: int
