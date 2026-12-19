from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


CurrencyCode = Literal["USD", "EUR", "INR", "GBP", "JPY"]

ManufacturingMethodId = Literal[
    "fdm_3d_printing",
    "sla_3d_printing",
    "cnc_machining",
    "laser_cutting",
    "sheet_metal_fabrication",
    "injection_molding",
    "pcb_fabrication",
    "electronics_assembly",
]


class BomItemInput(BaseModel):
    id: Optional[str] = None
    part_number: str = Field(..., min_length=1, max_length=120)
    component_name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)
    category: str = Field(default="electronics", max_length=80)
    quantity: int = Field(default=1, ge=1, le=1000000)
    manufacturer: str = Field(default="", max_length=140)
    supplier: str = Field(default="Unassigned (needs distributor quote)", max_length=140)
    unit_price: float = Field(default=0.0, ge=0.0)
    price_status: Literal["estimated", "verified"] = "estimated"
    currency: CurrencyCode = "USD"
    datasheet_url: str = Field(default="", max_length=400)
    availability: str = Field(default="Unverified", max_length=120)
    alternative_parts: List[str] = Field(default_factory=list)


class CostCalculatorOverrides(BaseModel):
    currency: CurrencyCode = "USD"
    production_quantity: int = Field(default=10, ge=1, le=10000000)
    pcb_cost_per_unit: Optional[float] = Field(default=None, ge=0.0)
    battery_cost_per_unit: Optional[float] = Field(default=None, ge=0.0)
    enclosure_cost_per_unit: Optional[float] = Field(default=None, ge=0.0)
    assembly_cost_per_unit: Optional[float] = Field(default=None, ge=0.0)
    manufacturing_nre_cost: Optional[float] = Field(default=None, ge=0.0)
    packaging_cost_per_unit: Optional[float] = Field(default=None, ge=0.0)
    shipping_estimate_total: Optional[float] = Field(default=None, ge=0.0)
    testing_cost_total: Optional[float] = Field(default=None, ge=0.0)


class ManufacturingPlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    project_id: Optional[str] = None
    cad_design_id: Optional[str] = None
    circuit_design_id: Optional[str] = None
    currency: CurrencyCode = "USD"
    production_quantity: int = Field(default=10, ge=1, le=10000000)
    primary_method: ManufacturingMethodId = "fdm_3d_printing"
    enclosure_material: str = Field(default="abs", max_length=80)
    auto_populate_from_project: bool = True


class ManufacturingPlanUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = None
    currency: Optional[CurrencyCode] = None
    production_quantity: Optional[int] = Field(default=None, ge=1, le=10000000)
    primary_method: Optional[ManufacturingMethodId] = None
    enclosure_material: Optional[str] = None
    bom_items_json: Optional[List[BomItemInput]] = None
    cost_overrides: Optional[CostCalculatorOverrides] = None


class Print3DSliceRequest(BaseModel):
    printer_profile: str = Field(default="prusa_mk4", max_length=80)
    material_id: str = Field(default="petg", max_length=60)
    layer_height_mm: float = Field(default=0.20, ge=0.05, le=0.60)
    infill_pct: int = Field(default=20, ge=5, le=100)
    supports_enabled: bool = True
    nozzle_temp_c: int = Field(default=240, ge=170, le=350)
    bed_temp_c: int = Field(default=80, ge=20, le=130)
    strict_slicer_gcode: bool = Field(
        default=False,
        description="If true, require CuraEngine or PrusaSlicer CLI on host before claiming validated G-code.",
    )


class SupplierItemCreate(BaseModel):
    supplier_name: str = Field(..., min_length=2, max_length=140)
    product_name: str = Field(..., min_length=2, max_length=200)
    manufacturer: str = Field(default="", max_length=140)
    manufacturer_part_number: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="electronics", max_length=80)
    unit_price: Optional[float] = Field(default=None, ge=0.0)
    currency: CurrencyCode = "USD"
    price_verified: bool = False
    moq: int = Field(default=1, ge=1)
    lead_time_days: Optional[int] = Field(default=None, ge=0)
    availability_status: str = Field(default="unverified_check_supplier", max_length=60)
    datasheet_url: str = Field(default="", max_length=400)
    product_url: str = Field(default="", max_length=400)
    notes: str = Field(default="", max_length=1000)


class SupplierItemUpdate(BaseModel):
    supplier_name: Optional[str] = Field(default=None, min_length=2, max_length=140)
    product_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    manufacturer: Optional[str] = Field(default=None, max_length=140)
    unit_price: Optional[float] = Field(default=None, ge=0.0)
    currency: Optional[CurrencyCode] = None
    price_verified: Optional[bool] = None
    moq: Optional[int] = Field(default=None, ge=1)
    lead_time_days: Optional[int] = Field(default=None, ge=0)
    availability_status: Optional[str] = Field(default=None, max_length=60)
    datasheet_url: Optional[str] = Field(default=None, max_length=400)
    product_url: Optional[str] = Field(default=None, max_length=400)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SupplierItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: Optional[str] = None
    supplier_name: str
    product_name: str
    manufacturer: str
    manufacturer_part_number: str
    category: str
    unit_price: Optional[float] = None
    currency: str
    price_verified: bool
    moq: int
    lead_time_days: Optional[int] = None
    availability_status: str
    datasheet_url: str
    product_url: str
    last_verified_at: Optional[datetime] = None
    is_curated_reference: bool
    notes: str
    created_at: datetime
    updated_at: datetime


class ManufacturingPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    project_id: Optional[str] = None
    cad_design_id: Optional[str] = None
    circuit_design_id: Optional[str] = None
    name: str
    description: str
    currency: str
    production_quantity: int
    primary_method: str
    enclosure_material: str
    bom_items_json: List[Dict[str, Any]]
    cost_breakdown_json: Dict[str, Any]
    dfm_report_json: Dict[str, Any]
    print_3d_json: Dict[str, Any]
    documentation_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ManufacturingPlanListResponse(BaseModel):
    items: List[ManufacturingPlanOut]
    total: int


class ManufacturingExportRequest(BaseModel):
    format: Literal["bom_csv", "documentation_md", "plan_json", "print_profile_ini", "preview_gcode"] = "documentation_md"
    save_to_project: bool = False
