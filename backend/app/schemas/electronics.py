from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

COMPONENT_CATEGORIES = (
    "resistor",
    "capacitor",
    "inductor",
    "diode",
    "led",
    "transistor",
    "mosfet",
    "voltage_regulator",
    "microcontroller",
    "dev_board",
    "sensor",
    "motor",
    "motor_driver",
    "relay",
    "display",
    "battery",
    "connector",
    "switch",
    "comm_module",
    "pmic",
)

ComponentCategory = Literal[
    "resistor",
    "capacitor",
    "inductor",
    "diode",
    "led",
    "transistor",
    "mosfet",
    "voltage_regulator",
    "microcontroller",
    "dev_board",
    "sensor",
    "motor",
    "motor_driver",
    "relay",
    "display",
    "battery",
    "connector",
    "switch",
    "comm_module",
    "pmic",
]

CalculatorType = Literal[
    "ohms_law",
    "resistor_network",
    "voltage_divider",
    "power",
    "led_resistor",
    "battery_capacity",
    "regulator_efficiency",
    "rc_circuit",
    "motor_current",
    "trace_width",
]


class ElectronicComponentCreate(BaseModel):
    category: ComponentCategory
    name: str = Field(min_length=2, max_length=180)
    manufacturer: str = Field(default="", max_length=120)
    part_number: str = Field(default="", max_length=120)
    package: str = Field(default="", max_length=80)
    footprint: str = Field(default="", max_length=160)
    symbol_type: str = Field(default="ic", max_length=60)
    datasheet_url: str = Field(default="", max_length=400)
    source_reference: str = Field(min_length=3, max_length=240)
    ratings_json: Dict[str, Any] = Field(default_factory=dict)
    pins_json: List[Dict[str, Any]] = Field(default_factory=list)


class ElectronicComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    category: str
    name: str
    manufacturer: str
    part_number: str
    package: str
    footprint: str
    symbol_type: str
    datasheet_url: str
    source_reference: str
    ratings_json: Dict[str, Any] = {}
    pins_json: List[Dict[str, Any]] = []
    is_curated: bool
    created_at: datetime


class ElectronicComponentListResponse(BaseModel):
    items: List[ElectronicComponentOut]
    total: int
    categories: List[str]


class CalculationRequest(BaseModel):
    calculator: CalculatorType
    inputs: Dict[str, Any]


class CalculationResponse(BaseModel):
    calculator: str
    formula: str
    results: Dict[str, Any]
    units: Dict[str, str]
    assumptions: List[str]
    warnings: List[str]
    result_type: str = "calculated_analytical"


class PowerSafetyRequest(BaseModel):
    chemistry: Literal["li_ion", "lipo", "lifepo4", "nimh", "alkaline", "usb_5v", "dc_mains"] = "li_ion"
    battery_voltage_v: float = Field(gt=0.1, le=200.0)
    nominal_current_ma: float = Field(ge=0.0, le=500000.0)
    peak_current_ma: float = Field(ge=0.0, le=500000.0)
    capacity_mah: float = Field(ge=0.0, le=500000.0)
    has_bms_protection: bool = True
    has_ntc_thermistor: bool = True
    has_fuse_or_ptc: bool = True
    ambient_temp_c: float = Field(default=25.0, ge=-40.0, le=120.0)
    regulator_type: Literal["buck", "ldo", "boost", "direct"] = "buck"
    system_rail_v: float = Field(default=3.3, gt=0.1, le=60.0)


class CircuitCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=4000)
    project_id: Optional[str] = None
    schematic_json: Dict[str, Any] = Field(default_factory=dict)
    pcb_json: Dict[str, Any] = Field(default_factory=dict)


class CircuitUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = None
    project_id: Optional[str] = None
    schematic_json: Optional[Dict[str, Any]] = None
    pcb_json: Optional[Dict[str, Any]] = None
    power_safety_json: Optional[Dict[str, Any]] = None


class CircuitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    name: str
    description: str
    version: int
    schematic_json: Dict[str, Any] = {}
    pcb_json: Dict[str, Any] = {}
    erc_drc_json: Dict[str, Any] = {}
    power_safety_json: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime


class CircuitListResponse(BaseModel):
    items: List[CircuitOut]
    total: int


class CircuitGenerateRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=8000)
    name: Optional[str] = Field(default=None, max_length=200)
    project_id: Optional[str] = None
    supply_voltage_v: Optional[float] = Field(default=None, gt=0.5, le=60.0)


class WiringDiagramRequest(BaseModel):
    board_type: str = Field(min_length=2, max_length=120)
    target_devices: str = Field(min_length=2, max_length=4000)
    project_id: Optional[str] = None


class PcbLayoutUpdateRequest(BaseModel):
    pcb_json: Dict[str, Any]


class PcbExportRequest(BaseModel):
    format: Literal["kicad_sch", "kicad_pcb", "bom_csv", "gerbers", "drill"] = "kicad_pcb"
    save_to_project: bool = False


class DatasheetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    project_file_id: Optional[str] = None
    component_id: Optional[str] = None
    filename: str
    page_count: int
    extracted_specs_json: List[Dict[str, Any]] = []
    pages_text_json: List[Dict[str, Any]] = []
    created_at: datetime


class DatasheetListResponse(BaseModel):
    items: List[DatasheetOut]
    total: int
