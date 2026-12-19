from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

MEMORY_TYPES = (
    "gadget_idea",
    "requirement",
    "component_selection",
    "design_decision",
    "budget_constraint",
    "technical_limitation",
    "preferred_technology",
    "discussion_insight",
    "progress_milestone",
    "unresolved_problem",
)

MemoryType = Literal[
    "gadget_idea",
    "requirement",
    "component_selection",
    "design_decision",
    "budget_constraint",
    "technical_limitation",
    "preferred_technology",
    "discussion_insight",
    "progress_milestone",
    "unresolved_problem",
]


class ProjectMemoryCreate(BaseModel):
    memory_type: MemoryType = "design_decision"
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=2, max_length=8000)
    importance: int = Field(default=3, ge=1, le=5)
    tags: List[str] = Field(default_factory=list, max_length=20)
    source_conversation_id: Optional[str] = None
    source_message_id: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class ProjectMemoryUpdate(BaseModel):
    memory_type: Optional[MemoryType] = None
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    content: Optional[str] = Field(default=None, min_length=2, max_length=8000)
    importance: Optional[int] = Field(default=None, ge=1, le=5)
    tags: Optional[List[str]] = None


class ProjectMemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: str
    source_conversation_id: Optional[str] = None
    source_message_id: Optional[str] = None
    memory_type: str
    title: str
    content: str
    importance: int
    tags_json: List[str] = []
    metadata_json: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime


class ProjectMemoryListResponse(BaseModel):
    items: List[ProjectMemoryOut]
    total: int


class MemoryExtractRequest(BaseModel):
    text: str = Field(min_length=10, max_length=16000)
    source_conversation_id: Optional[str] = None
    source_message_id: Optional[str] = None
    auto_save: bool = True


class MemoryExtractResponse(BaseModel):
    extracted: List[ProjectMemoryCreate]
    saved: List[ProjectMemoryOut]
