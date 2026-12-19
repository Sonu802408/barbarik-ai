from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


AgentId = Literal[
    "chief_engineer",
    "mechanical_engineer",
    "electronics_engineer",
    "pcb_engineer",
    "cad_engineer",
    "simulation_engineer",
    "firmware_engineer",
    "ai_software_engineer",
    "manufacturing_engineer",
    "safety_validation_engineer",
]

ApprovalActionType = Literal[
    "finalize_major_design",
    "purchase_components",
    "flash_physical_device",
    "delete_project_data",
    "external_cost_request",
    "destructive_operation",
]


class AgentDefinitionOut(BaseModel):
    id: str
    name: str
    role: str
    responsibility: str
    stage_order: int
    allowed_tools: List[str]
    input_schema: Dict[str, str]
    output_schema: Dict[str, str]
    approval_required_actions: List[str]


class AgentWorkflowConstraints(BaseModel):
    max_weight_g: Optional[float] = Field(default=None, ge=1.0, le=100000.0)
    enclosure_dims_mm: Optional[List[float]] = Field(default=None, min_length=3, max_length=3)
    pcb_dims_mm: Optional[List[float]] = Field(default=None, min_length=2, max_length=2)
    battery_dims_mm: Optional[List[float]] = Field(default=None, min_length=3, max_length=3)
    battery_capacity_mah: float = Field(default=1200.0, ge=20.0, le=100000.0)
    motor_current_ma: float = Field(default=0.0, ge=0.0, le=50000.0)
    supply_voltage_v: float = Field(default=3.3, ge=1.2, le=48.0)
    sensor_voltage_v: float = Field(default=3.3, ge=1.2, le=48.0)
    target_runtime_hours: float = Field(default=8.0, ge=0.1, le=8760.0)
    ambient_temp_c: float = Field(default=25.0, ge=-40.0, le=85.0)
    power_dissipation_w: float = Field(default=1.2, ge=0.05, le=500.0)
    wall_thickness_mm: float = Field(default=1.6, ge=0.2, le=20.0)
    production_quantity: int = Field(default=25, ge=1, le=1000000)
    target_board_id: str = Field(default="esp32_devkit", max_length=80)
    manufacturing_method: str = Field(default="fdm_3d_printing", max_length=80)
    enclosure_material: str = Field(default="abs", max_length=80)


class AgentWorkflowStartRequest(BaseModel):
    project_id: str
    goal: str = Field(..., min_length=5, max_length=4000)
    archetype: Literal["smart_wearable", "small_robot", "iot_sensor", "custom_gadget"] = "custom_gadget"
    constraints: AgentWorkflowConstraints = Field(default_factory=AgentWorkflowConstraints)
    use_ai_enrichment: bool = Field(
        default=False,
        description="If true and AI provider is configured, Chief/Safety agents also run LLM synthesis alongside real deterministic tools.",
    )
    max_retries: int = Field(default=1, ge=0, le=3)
    timeout_seconds: int = Field(default=30, ge=2, le=120)
    save_decisions_to_memory: bool = True
    simulate_transient_failure_agent: Optional[str] = Field(
        default=None,
        description="Optional test hook to verify retry & failure recovery on a specific agent.",
    )


class AgentTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    project_id: str
    agent_id: str
    title: str
    stage_order: int
    depends_on_json: List[str]
    status: str
    attempts: int
    max_retries: int
    allowed_tools_json: List[str]
    tools_called_json: List[str]
    input_json: Dict[str, Any]
    output_json: Dict[str, Any]
    error_message: str
    duration_ms: int
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime


class AgentMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    task_id: Optional[str] = None
    project_id: str
    source_agent: str
    target_agent: str
    message_type: str
    context_json: Dict[str, Any]
    input_data_json: Dict[str, Any]
    output_data_json: Dict[str, Any]
    status: str
    created_at: datetime


class AgentApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    task_id: Optional[str] = None
    project_id: str
    requesting_agent: str
    action_type: str
    title: str
    description: str
    payload_json: Dict[str, Any]
    status: str
    decision_note: str
    decided_by: Optional[str] = None
    decided_at: Optional[datetime] = None
    created_at: datetime


class AgentAuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: Optional[str] = None
    task_id: Optional[str] = None
    project_id: str
    agent_id: str
    event_type: str
    tool_name: str
    allowed: bool
    api_tokens: int
    details_json: Dict[str, Any]
    created_at: datetime


class AgentWorkflowRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: str
    goal: str
    archetype: str
    status: str
    execution_mode: str
    max_retries: int
    timeout_seconds: int
    api_calls_used: int
    tokens_used: int
    cancel_requested: bool
    constraints_json: Dict[str, Any]
    summary_report_json: Dict[str, Any]
    conflicts_json: List[Dict[str, Any]]
    timeline_json: List[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class AgentWorkflowRunDetailOut(AgentWorkflowRunOut):
    tasks: List[AgentTaskOut] = Field(default_factory=list)
    messages: List[AgentMessageOut] = Field(default_factory=list)
    approvals: List[AgentApprovalOut] = Field(default_factory=list)
    audit_logs: List[AgentAuditLogOut] = Field(default_factory=list)


class AgentApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    decision_note: str = Field(default="", max_length=1000)


class AgentActionRequest(BaseModel):
    agent_id: AgentId
    action_type: ApprovalActionType
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(default="", max_length=1000)
    payload: Dict[str, Any] = Field(default_factory=dict)


class AgentToolPermissionTestRequest(BaseModel):
    project_id: str
    agent_id: AgentId
    tool_name: str = Field(..., min_length=2, max_length=100)
