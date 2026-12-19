from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

COMPONENT_TYPES = (
    "enclosure",
    "screw",
    "nut",
    "bolt",
    "bracket",
    "hinge",
    "gear",
    "shaft",
    "bearing",
    "mounting_plate",
    "button",
    "connector",
    "ventilation",
    "battery_compartment",
    "sensor_mount",
    "pcb_board",
    "box",
    "cylinder",
    "sphere",
)

JOINT_TYPES = ("fixed", "revolute", "slider")

EXPORT_FORMATS = ("stl", "obj", "glb", "3mf", "scad", "fcmacro", "json", "step")

CadGenerationMode = Literal[
    "parametric",
    "ai_parametric",
    "sketch_to_3d",
    "modify_existing",
    "text_to_3d_external",
    "image_to_3d_external",
]


class CadDesignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=4000)
    project_id: Optional[str] = None
    unit: Literal["mm", "cm", "m"] = "mm"
    scene_json: Dict[str, Any] = Field(default_factory=dict)
    commit_note: str = Field(default="Initial CAD design", max_length=280)


class CadDesignUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = None
    project_id: Optional[str] = None
    scene_json: Optional[Dict[str, Any]] = None
    create_version_snapshot: bool = False
    commit_note: str = Field(default="Updated 3D design", max_length=280)


class CadDesignDuplicateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    project_id: Optional[str] = None


class CadVersionCreateRequest(BaseModel):
    commit_note: str = Field(min_length=2, max_length=280)


class CadExportRequest(BaseModel):
    format: Literal["stl", "obj", "glb", "3mf", "scad", "fcmacro", "json", "step"] = "stl"
    save_to_project: bool = False
    explode_factor: float = Field(default=0.0, ge=0.0, le=3.0)


class CadGenerateRequest(BaseModel):
    mode: CadGenerationMode = "parametric"
    prompt: str = Field(min_length=3, max_length=8000)
    name: Optional[str] = Field(default=None, max_length=200)
    project_id: Optional[str] = None
    base_design_id: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    image_base64: Optional[str] = Field(default=None, max_length=6_000_000)
    image_mime_type: Optional[str] = Field(default=None, max_length=60)


class CadVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    design_id: str
    version_number: int
    commit_note: str
    scene_json: Dict[str, Any]
    analysis_json: Dict[str, Any]
    created_at: datetime


class CadDesignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    parent_design_id: Optional[str] = None
    name: str
    description: str
    unit: str
    version: int
    scene_json: Dict[str, Any] = {}
    analysis_json: Dict[str, Any] = {}
    generation_meta_json: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime


class CadDesignListResponse(BaseModel):
    items: List[CadDesignOut]
    total: int


class CadCapabilitiesResponse(BaseModel):
    supported_export_formats: Dict[str, Dict[str, Any]]
    external_cad_tools: Dict[str, Any]
    external_3d_ai_providers: Dict[str, Any]
    materials: Dict[str, Dict[str, Any]]
    component_types: List[str]
    limitations_note: str
