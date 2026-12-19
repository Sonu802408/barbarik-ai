from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

SimulationDomain = Literal[
    "electronics",
    "mechanical",
    "thermal",
    "robotics",
    "motion_physics",
    "environmental",
]

SimulationStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class SimulationCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    domain: SimulationDomain
    simulation_type: str = Field(..., min_length=2, max_length=80)
    requested_engine: str = Field(default="auto", max_length=80)
    project_id: Optional[str] = None
    cad_design_id: Optional[str] = None
    cad_version: Optional[int] = None
    circuit_design_id: Optional[str] = None
    circuit_version: Optional[int] = None
    inputs_json: Dict[str, Any] = Field(default_factory=dict)
    simulate_cancel_at_step: Optional[int] = Field(
        default=None,
        description="Optional cooperative test hook to cancel mid-execution safely.",
    )


class SimulationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    cad_design_id: Optional[str] = None
    cad_version: Optional[int] = None
    circuit_design_id: Optional[str] = None
    circuit_version: Optional[int] = None
    name: str
    domain: str
    simulation_type: str
    requested_engine: str
    actual_solver: str
    execution_mode: str
    ran_real_solver: bool
    status: str
    progress_pct: int
    cancel_requested: bool
    inputs_json: Dict[str, Any]
    assumptions_json: Dict[str, Any]
    results_json: Dict[str, Any]
    report_json: Dict[str, Any]
    logs_json: List[Dict[str, Any]]
    artifacts_json: Dict[str, Any]
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[float] = None
    created_at: datetime
    updated_at: datetime


class SimulationListResponse(BaseModel):
    items: List[SimulationRunOut]
    total: int


class SimulationCompareRequest(BaseModel):
    run_ids: List[str] = Field(..., min_length=2, max_length=6)
    include_ai_summary: bool = False


class SimulationCompareResponse(BaseModel):
    runs: List[SimulationRunOut]
    metric_comparison: List[Dict[str, Any]]
    ai_comparison: Optional[str] = None
    ai_used: bool = False


class SimulationExportRequest(BaseModel):
    format: Literal[
        "report_md",
        "report_json",
        "spice_cir",
        "wokwi_json",
        "calculix_inp",
        "freecad_py",
        "urdf",
        "sdf",
    ] = "report_md"
    save_to_project: bool = False


class SimulationAiRecommendRequest(BaseModel):
    project_id: Optional[str] = None
    goal: str = Field(..., min_length=3, max_length=2000)
    proposed_domain: Optional[SimulationDomain] = None
    proposed_simulation_type: Optional[str] = None
    proposed_inputs: Dict[str, Any] = Field(default_factory=dict)


class SimulationAiExplainRequest(BaseModel):
    run_id: str
    question: str = Field(
        default="Explain these simulation results, failed conditions, and recommended design changes.",
        max_length=1500,
    )
