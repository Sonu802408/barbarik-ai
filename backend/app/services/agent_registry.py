import re
from typing import Any, Dict, List

AGENT_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "chief_engineer": {
        "id": "chief_engineer",
        "name": "Chief Engineering Agent",
        "role": "System Architect & Orchestrator",
        "responsibility": (
            "Understands the complete project, decomposes goals into DAG tasks, assigns work to specialized agents, "
            "combines domain reports, detects cross-domain conflicts, and tracks overall progress."
        ),
        "stage_order": 0,
        "allowed_tools": [
            "project_context.read",
            "memory.read",
            "memory.write",
            "orchestrator.assign_tasks",
            "conflict.detect",
            "approval.request",
        ],
        "input_schema": {"goal": "str", "archetype": "str", "constraints": "dict", "project_context": "str"},
        "output_schema": {"execution_plan": "list", "conflicts": "list", "combined_summary": "dict"},
        "approval_required_actions": ["finalize_major_design", "delete_project_data"],
    },
    "mechanical_engineer": {
        "id": "mechanical_engineer",
        "name": "Mechanical Engineering Agent",
        "role": "Enclosure, Structure & Materials Lead",
        "responsibility": (
            "Designs enclosure envelope, mechanical components, dimensions, assembly strategy, material selection, "
            "and performs mechanical design reviews."
        ),
        "stage_order": 1,
        "allowed_tools": [
            "cad.analyze_scene",
            "manufacturing.query_materials",
            "manufacturing.evaluate_dfm",
        ],
        "input_schema": {"archetype": "str", "enclosure_dims_mm": "list", "material_id": "str", "wall_thickness_mm": "float"},
        "output_schema": {"enclosure_dims_mm": "list", "inner_cavity_mm": "list", "material": "dict", "estimated_mech_mass_g": "float"},
        "approval_required_actions": ["finalize_major_design"],
    },
    "electronics_engineer": {
        "id": "electronics_engineer",
        "name": "Electronics Agent",
        "role": "Circuit Architecture & Power Lead",
        "responsibility": (
            "Defines circuit architecture, component selection, wiring topology, electrical calculations "
            "(battery life, power budget, trace width), and sensor/actuator integration."
        ),
        "stage_order": 1,
        "allowed_tools": [
            "electronics.query_components",
            "electronics.calculate_battery_life",
            "electronics.analyze_power_safety",
            "electronics.run_erc",
        ],
        "input_schema": {"archetype": "str", "supply_voltage_v": "float", "sensor_voltage_v": "float", "battery_capacity_mah": "float", "motor_current_ma": "float"},
        "output_schema": {"selected_components": "list", "battery_runtime_hours": "float", "total_load_ma": "float", "power_safety": "dict"},
        "approval_required_actions": ["purchase_components"],
    },
    "cad_engineer": {
        "id": "cad_engineer",
        "name": "3D CAD Agent",
        "role": "Parametric Geometry & Assembly Lead",
        "responsibility": (
            "Executes parametric 3D model generation workflows, computes bounding-box assembly clearances, "
            "and prepares STEP/STL/OBJ export readiness."
        ),
        "stage_order": 1,
        "allowed_tools": [
            "cad.list_designs",
            "cad.analyze_scene",
            "cad.export_check",
        ],
        "input_schema": {"enclosure_dims_mm": "list", "wall_thickness_mm": "float", "existing_cad_count": "int"},
        "output_schema": {"bounding_box_mm": "dict", "clearance_checks": "list", "export_formats": "list"},
        "approval_required_actions": [],
    },
    "ai_software_engineer": {
        "id": "ai_software_engineer",
        "name": "AI and Software Agent",
        "role": "Edge AI, APIs & Companion App Lead",
        "responsibility": (
            "Designs Edge AI/TinyML architecture, telemetry APIs, data management pipelines, "
            "and mobile/desktop companion software scaffolds."
        ),
        "stage_order": 1,
        "allowed_tools": [
            "firmware.configure_tinyml",
            "firmware.generate_companion_scaffold",
            "ai.check_provider",
        ],
        "input_schema": {"archetype": "str", "target_board_id": "str"},
        "output_schema": {"tinyml_feasibility": "dict", "companion_platform": "str", "api_architecture": "dict"},
        "approval_required_actions": ["external_cost_request"],
    },
    "pcb_engineer": {
        "id": "pcb_engineer",
        "name": "PCB Agent",
        "role": "Layout, Footprint & DRC Lead",
        "responsibility": (
            "Reviews schematics, assigns SMD/THT footprints, validates PCB outline constraints, "
            "runs DRC checks, and prepares Gerber/Excellon/CPL manufacturing outputs."
        ),
        "stage_order": 2,
        "allowed_tools": [
            "pcb.sync_from_schematic",
            "pcb.run_drc",
            "pcb.check_capabilities",
        ],
        "input_schema": {"pcb_dims_mm": "list", "total_load_ma": "float", "selected_components": "list"},
        "output_schema": {"pcb_dims_mm": "list", "recommended_trace_mm": "float", "drc_status": "str", "kicad_cli_ready": "bool"},
        "approval_required_actions": ["finalize_major_design"],
    },
    "firmware_engineer": {
        "id": "firmware_engineer",
        "name": "Firmware Agent",
        "role": "Embedded Code, Drivers & Debug Lead",
        "responsibility": (
            "Generates MCU firmware structures, peripheral drivers, communication bus profiles, "
            "runs compiler/AST syntax validation, and diagnoses pin/memory issues."
        ),
        "stage_order": 2,
        "allowed_tools": [
            "firmware.probe_toolchains",
            "firmware.validate_and_compile",
            "firmware.diagnose_local",
        ],
        "input_schema": {"target_board_id": "str", "archetype": "str"},
        "output_schema": {"board_name": "str", "build_status": "str", "memory_usage": "dict", "toolchain_ready": "bool"},
        "approval_required_actions": ["flash_physical_device"],
    },
    "simulation_engineer": {
        "id": "simulation_engineer",
        "name": "Simulation Agent",
        "role": "Physics Solvers & Margin Verification Lead",
        "responsibility": (
            "Plans multi-domain physics simulations, configures solver inputs, executes NumPy/SciPy numerical solvers, "
            "and interprets thermal, power, and mechanical margins."
        ),
        "stage_order": 2,
        "allowed_tools": [
            "simulation.check_capabilities",
            "simulation.run_physics_solver",
        ],
        "input_schema": {"power_dissipation_w": "float", "ambient_temp_c": "float", "enclosure_dims_mm": "list"},
        "output_schema": {"solver_used": "str", "peak_temp_c": "float", "thermal_margin_c": "float", "metrics": "dict"},
        "approval_required_actions": [],
    },
    "manufacturing_engineer": {
        "id": "manufacturing_engineer",
        "name": "Manufacturing Agent",
        "role": "BOM, Costing, DFM & Assembly Lead",
        "responsibility": (
            "Builds verified/estimated BOMs, calculates 10-bucket production costs, selects processes & materials, "
            "evaluates DFM geometry rules, and plans assembly."
        ),
        "stage_order": 2,
        "allowed_tools": [
            "manufacturing.build_bom",
            "manufacturing.recalculate_cost",
            "manufacturing.evaluate_dfm",
            "manufacturing.query_suppliers",
        ],
        "input_schema": {"production_quantity": "int", "manufacturing_method": "str", "enclosure_material": "str"},
        "output_schema": {"bom_count": "int", "estimated_unit_cost_usd": "float", "dfm_status": "str"},
        "approval_required_actions": ["purchase_components", "external_cost_request"],
    },
    "safety_validation_engineer": {
        "id": "safety_validation_engineer",
        "name": "Safety and Validation Agent",
        "role": "Compliance, Risk & Verification Lead",
        "responsibility": (
            "Audits electrical risks, mechanical pinch/wall hazards, battery thermal/UN38.3 safety, "
            "thermal touch limits, software/OTA security, and compiles verification test plans."
        ),
        "stage_order": 3,
        "allowed_tools": [
            "electronics.analyze_power_safety",
            "simulation.verify_margins",
            "firmware.audit_security",
            "approval.request",
        ],
        "input_schema": {"domain_outputs": "dict", "constraints": "dict"},
        "output_schema": {"risk_register": "list", "overall_safety_status": "str", "verification_requirements": "list"},
        "approval_required_actions": ["finalize_major_design", "destructive_operation"],
    },
}

APPROVAL_REQUIRED_ACTIONS = {
    "finalize_major_design",
    "purchase_components",
    "flash_physical_device",
    "delete_project_data",
    "external_cost_request",
    "destructive_operation",
}

_SECRET_PATTERNS = [
    (re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"), "[REDACTED_GEMINI_KEY]"),
    (re.compile(r"(sk-[A-Za-z0-9\-_]{16,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(Bearer\s+[A-Za-z0-9\-_.]{16,})", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
]


def redact_secrets(value: Any) -> Any:
    """Recursively strip credentials/API tokens before persisting agent logs or messages."""
    if isinstance(value, str):
        out = value
        for pat, repl in _SECRET_PATTERNS:
            out = pat.sub(repl, out)
        return out
    if isinstance(value, list):
        return [redact_secrets(v) for v in value]
    if isinstance(value, dict):
        clean: Dict[str, Any] = {}
        for k, v in value.items():
            kl = str(k).lower()
            if any(s in kl for s in ("api_key", "secret", "password", "token", "private_key")):
                clean[k] = "[REDACTED]"
            else:
                clean[k] = redact_secrets(v)
        return clean
    return value


def list_agent_definitions() -> List[Dict[str, Any]]:
    return list(AGENT_DEFINITIONS.values())
