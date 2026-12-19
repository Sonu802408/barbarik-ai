from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

PROJECT_STATUSES = (
    "concept",
    "architecture",
    "prototyping",
    "validation",
    "manufacturing_ready",
    "archived",
)

ProjectStatus = Literal[
    "concept",
    "architecture",
    "prototyping",
    "validation",
    "manufacturing_ready",
    "archived",
]


class ProjectComponentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    part_number: Optional[str] = Field(default=None, max_length=120)
    subsystem: str = Field(default="general", min_length=1, max_length=80)
    quantity: int = Field(default=1, ge=1, le=100000)
    notes: str = Field(default="", max_length=2000)
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class ProjectComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    name: str
    part_number: Optional[str]
    subsystem: str
    quantity: int
    notes: str
    metadata_json: Dict[str, Any]
    created_at: datetime


class ProjectHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    actor_id: Optional[str]
    event_type: str
    module_name: str
    summary: str
    payload_json: Dict[str, Any]
    created_at: datetime


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=10000)
    category: str = Field(default="original_invention", min_length=2, max_length=80)
    status: ProjectStatus = "concept"
    specifications_json: Dict[str, Any] = Field(default_factory=dict)
    architecture_json: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "category")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=10000)
    category: Optional[str] = Field(default=None, min_length=2, max_length=80)
    status: Optional[ProjectStatus] = None
    specifications_json: Optional[Dict[str, Any]] = None
    architecture_json: Optional[Dict[str, Any]] = None
    cad_metadata_json: Optional[Dict[str, Any]] = None
    electronics_json: Optional[Dict[str, Any]] = None
    simulation_summary_json: Optional[Dict[str, Any]] = None
    bom_summary_json: Optional[Dict[str, Any]] = None
    documentation_json: Optional[Dict[str, Any]] = None


class ProjectSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    name: str
    description: str
    category: str
    status: str
    specifications_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    component_count: int = 0
    file_count: int = 0


class ProjectDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    name: str
    description: str
    category: str
    status: str
    specifications_json: Dict[str, Any]
    architecture_json: Dict[str, Any]
    cad_metadata_json: Dict[str, Any]
    electronics_json: Dict[str, Any]
    simulation_summary_json: Dict[str, Any]
    bom_summary_json: Dict[str, Any]
    documentation_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    components: List[ProjectComponentOut] = []
    history: List[ProjectHistoryOut] = []
    file_count: int = 0


class ProjectListResponse(BaseModel):
    items: List[ProjectSummaryOut]
    total: int
    categories: List[str]
