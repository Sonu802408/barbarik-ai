from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

ENGINEERING_DOMAINS = (
    "mechanical_engineering",
    "electrical_engineering",
    "electronics",
    "embedded_systems",
    "robotics",
    "computer_science",
    "artificial_intelligence",
    "wireless_communication",
    "materials_engineering",
    "manufacturing",
    "optics",
    "acoustics",
    "thermal_engineering",
    "power_systems",
    "control_systems",
)

KNOWLEDGE_ENTRY_TYPES = (
    "technology",
    "component",
    "domain",
    "design_method",
    "protocol",
    "material",
    "manufacturing_method",
    "standard",
)

KnowledgeEntryType = Literal[
    "technology",
    "component",
    "domain",
    "design_method",
    "protocol",
    "material",
    "manufacturing_method",
    "standard",
]

BREAKDOWN_SECTIONS = (
    "project_overview",
    "problem_statement",
    "proposed_solution",
    "functional_architecture",
    "mechanical_architecture",
    "electronics_architecture",
    "software_architecture",
    "ai_architecture",
    "power_architecture",
    "communication_architecture",
    "component_categories",
    "development_tools",
    "estimated_budget",
    "development_stages",
    "testing_requirements",
    "safety_considerations",
)

ALLOWED_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp"}


class ImageAttachmentInput(BaseModel):
    filename: str = Field(min_length=1, max_length=180)
    mime_type: str = Field(min_length=5, max_length=60)
    base64_data: str = Field(min_length=8, max_length=6_000_000)

    @field_validator("mime_type")
    @classmethod
    def validate_mime(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if cleaned not in ALLOWED_IMAGE_MIMES:
            raise ValueError(f"Unsupported image MIME type '{cleaned}'. Allowed: PNG, JPEG, WEBP.")
        return cleaned


class GadgetAnalyzeRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    idea_prompt: str = Field(min_length=5, max_length=16000)
    project_id: Optional[str] = None
    reference_product: str = Field(default="", max_length=4000)
    requirements_overrides: Dict[str, Any] = Field(default_factory=dict)
    attachments: List[ImageAttachmentInput] = Field(default_factory=list, max_length=4)
    project_file_ids: List[str] = Field(default_factory=list, max_length=8)
    temperature: float = Field(default=0.25, ge=0.0, le=1.0)
    max_tokens: int = Field(default=4096, ge=512, le=8192)


class RequirementsUpdateRequest(BaseModel):
    requirements_json: Dict[str, Any]
    reanalyze: bool = False


class CompareAlternativesRequest(BaseModel):
    criteria: str = Field(
        default="cost, power efficiency, complexity, manufacturability, and time to prototype",
        min_length=3,
        max_length=1000,
    )
    extra_options: List[str] = Field(default_factory=list, max_length=6)


class RoadmapStageItem(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    stage: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=200)
    deliverables: List[str] = Field(default_factory=list)
    domains: List[str] = Field(default_factory=list)
    verification_gate: str = Field(default="")
    status: Literal["pending", "in_progress", "completed", "blocked"] = "pending"


class RoadmapUpdateRequest(BaseModel):
    stages: List[RoadmapStageItem] = Field(min_length=1, max_length=20)


class CreateProjectFromAnalysisRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    category: str = Field(default="original_invention", min_length=2, max_length=80)
    include_preliminary_components: bool = True


class FollowUpChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=12000)


class GadgetAnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    conversation_id: Optional[str] = None
    title: str
    idea_prompt: str
    reference_product: str
    attachments_json: List[Dict[str, Any]] = []
    requirements_json: Dict[str, Any] = {}
    domains_json: List[Dict[str, Any]] = []
    feasibility_json: Dict[str, Any] = {}
    breakdown_json: Dict[str, Any] = {}
    alternatives_json: List[Dict[str, Any]] = []
    roadmap_json: List[Dict[str, Any]] = []
    provider: Optional[str] = None
    model: Optional[str] = None
    revision: int
    created_at: datetime
    updated_at: datetime


class GadgetAnalysisListResponse(BaseModel):
    items: List[GadgetAnalysisOut]
    total: int


class KnowledgeEntryCreate(BaseModel):
    entry_type: KnowledgeEntryType
    name: str = Field(min_length=2, max_length=180)
    domain: str = Field(min_length=2, max_length=80)
    summary: str = Field(min_length=5, max_length=4000)
    specs_json: Dict[str, Any] = Field(default_factory=dict)
    applicable_domains: List[str] = Field(default_factory=list, max_length=15)
    source_reference: str = Field(min_length=3, max_length=240)
    tags: List[str] = Field(default_factory=list, max_length=20)


class KnowledgeEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    entry_type: str
    name: str
    domain: str
    summary: str
    specs_json: Dict[str, Any] = {}
    applicable_domains_json: List[str] = []
    source_reference: str
    tags_json: List[str] = []
    is_curated: bool
    created_at: datetime
    updated_at: datetime


class KnowledgeListResponse(BaseModel):
    items: List[KnowledgeEntryOut]
    total: int
    entry_types: List[str]
    domains: List[str]
