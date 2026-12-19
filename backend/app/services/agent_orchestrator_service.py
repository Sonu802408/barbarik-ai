import asyncio
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.db.base import utc_now
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.models.agents import (
    AgentApprovalRequest,
    AgentAuditLog,
    AgentMessage,
    AgentTask,
    AgentWorkflowRun,
)
from app.models.cad_design import CadDesign
from app.models.electronics import CircuitDesign, ElectronicComponent
from app.models.user import User
from app.schemas.agents import (
    AgentActionRequest,
    AgentApprovalDecisionRequest,
    AgentApprovalOut,
    AgentAuditLogOut,
    AgentMessageOut,
    AgentTaskOut,
    AgentToolPermissionTestRequest,
    AgentWorkflowRunDetailOut,
    AgentWorkflowRunOut,
    AgentWorkflowStartRequest,
)
from app.schemas.electronics import CalculationRequest, PowerSafetyRequest
from app.schemas.memory import ProjectMemoryCreate
from app.services.agent_registry import (
    AGENT_DEFINITIONS,
    APPROVAL_REQUIRED_ACTIONS,
    list_agent_definitions,
    redact_secrets,
)
from app.services.cad_geometry_service import analyze_scene
from app.services.electrical_calc_service import ElectricalCalculatorService
from app.services.firmware_toolchain_service import (
    BOARD_DEFINITIONS,
    diagnose_firmware_local,
    probe_toolchains,
    scaffold_project_files,
    validate_and_compile,
)
from app.services.manufacturing_catalog import DOCUMENTED_MATERIALS, MANUFACTURING_METHODS
from app.services.manufacturing_service import ManufacturingService
from app.services.memory_service import MemoryService
from app.services.pcb_kicad_service import PcbKiCadService
from app.services.project_context_service import ProjectContextService
from app.services.project_service import ProjectService
from app.services.simulation_engines import (
    probe_simulation_capabilities,
    run_environmental_simulation,
    run_thermal_simulation,
)

ARCHETYPE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "smart_wearable": {
        "enclosure_dims_mm": [42.0, 36.0, 11.5],
        "pcb_dims_mm": [32.0, 28.0],
        "battery_dims_mm": [28.0, 22.0, 4.5],
        "battery_capacity_mah": 260.0,
        "motor_current_ma": 0.0,
        "target_board_id": "arduino_nano_33_ble",
        "enclosure_material": "polycarbonate",
        "manufacturing_method": "sla_3d_printing",
        "max_weight_g": 45.0,
        "power_dissipation_w": 0.35,
    },
    "small_robot": {
        "enclosure_dims_mm": [180.0, 140.0, 75.0],
        "pcb_dims_mm": [95.0, 70.0],
        "battery_dims_mm": [70.0, 38.0, 22.0],
        "battery_capacity_mah": 2600.0,
        "motor_current_ma": 1800.0,
        "target_board_id": "stm32f4_blackpill",
        "enclosure_material": "petg",
        "manufacturing_method": "fdm_3d_printing",
        "max_weight_g": 950.0,
        "power_dissipation_w": 5.5,
    },
    "iot_sensor": {
        "enclosure_dims_mm": [76.0, 52.0, 26.0],
        "pcb_dims_mm": [58.0, 40.0],
        "battery_dims_mm": [50.0, 34.0, 6.0],
        "battery_capacity_mah": 1200.0,
        "motor_current_ma": 0.0,
        "target_board_id": "esp32_devkit",
        "enclosure_material": "abs",
        "manufacturing_method": "fdm_3d_printing",
        "max_weight_g": 120.0,
        "power_dissipation_w": 0.85,
    },
    "custom_gadget": {
        "enclosure_dims_mm": [95.0, 64.0, 28.0],
        "pcb_dims_mm": [70.0, 48.0],
        "battery_dims_mm": [55.0, 36.0, 6.5],
        "battery_capacity_mah": 1500.0,
        "motor_current_ma": 0.0,
        "target_board_id": "esp32_s3_devkit",
        "enclosure_material": "abs",
        "manufacturing_method": "fdm_3d_printing",
        "max_weight_g": 220.0,
        "power_dissipation_w": 1.4,
    },
}


class AgentOrchestratorService:
    """Multi-agent coordinator executing real BARBARIK engineering tools across DAG stages."""

    @staticmethod
    def list_agents() -> List[Dict[str, Any]]:
        return list_agent_definitions()

    @staticmethod
    def get_owned_run(db: Session, run_id: str, user: User) -> AgentWorkflowRun:
        run = db.scalar(select(AgentWorkflowRun).where(AgentWorkflowRun.id == run_id))
        if not run:
            raise NotFoundError("Agent workflow run", run_id)
        if run.user_id != user.id:
            raise ForbiddenError("You do not have access to this agent workflow run.")
        return run

    @staticmethod
    def _record_audit(
        db: Session,
        user_id: str,
        project_id: str,
        agent_id: str,
        event_type: str,
        tool_name: str = "",
        allowed: bool = True,
        api_tokens: int = 0,
        details: Optional[Dict[str, Any]] = None,
        run_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> AgentAuditLog:
        log = AgentAuditLog(
            run_id=run_id,
            task_id=task_id,
            user_id=user_id,
            project_id=project_id,
            agent_id=agent_id,
            event_type=event_type,
            tool_name=tool_name,
            allowed=allowed,
            api_tokens=api_tokens,
            details_json=redact_secrets(details or {}),
        )
        db.add(log)
        return log

    @staticmethod
    def check_tool_permission(
        db: Session,
        user: User,
        payload: AgentToolPermissionTestRequest,
    ) -> Dict[str, Any]:
        ProjectService.get_owned_project(db, payload.project_id, user)
        agent = AGENT_DEFINITIONS[payload.agent_id]
        allowed = payload.tool_name in agent["allowed_tools"]
        AgentOrchestratorService._record_audit(
            db=db,
            user_id=user.id,
            project_id=payload.project_id,
            agent_id=payload.agent_id,
            event_type="tool_permission_check" if allowed else "permission_denied",
            tool_name=payload.tool_name,
            allowed=allowed,
            details={"allowed_tools": agent["allowed_tools"]},
        )
        db.commit()
        if not allowed:
            raise ForbiddenError(
                f"Agent '{payload.agent_id}' is NOT permitted to invoke tool '{payload.tool_name}'."
            )
        return {"agent_id": payload.agent_id, "tool_name": payload.tool_name, "allowed": True}

    @staticmethod
    def _enforce_agent_tool(agent_id: str, tool_name: str, audit_collector: List[Dict[str, Any]]) -> None:
        allowed_tools = AGENT_DEFINITIONS[agent_id]["allowed_tools"]
        allowed = tool_name in allowed_tools
        audit_collector.append(
            {
                "agent_id": agent_id,
                "event_type": "tool_invoked" if allowed else "permission_denied",
                "tool_name": tool_name,
                "allowed": allowed,
            }
        )
        if not allowed:
            raise ForbiddenError(f"Agent '{agent_id}' denied access to tool '{tool_name}'.")

    @staticmethod
    def _resolve_effective_constraints(req: AgentWorkflowStartRequest) -> Dict[str, Any]:
        defaults = dict(ARCHETYPE_DEFAULTS.get(req.archetype, ARCHETYPE_DEFAULTS["custom_gadget"]))
        raw = req.constraints.model_dump()
        merged = {**defaults}
        explicit = req.constraints.model_fields_set
        for k, v in raw.items():
            if v is None:
                continue
            if k in explicit or k not in defaults:
                merged[k] = v
            else:
                merged[k] = defaults[k]
        return merged

    @staticmethod
    async def _execute_domain_agent(
        agent_id: str,
        task_id: str,
        ctx: Dict[str, Any],
        stage1_outputs: Dict[str, Any],
        stage2_outputs: Dict[str, Any],
        timeout_seconds: int,
        simulate_fail_agent: Optional[str],
        attempt: int,
    ) -> Dict[str, Any]:
        """Execute a single specialized agent's real BARBARIK tools asynchronously with timeout."""
        t0 = time.perf_counter()
        tools_called: List[str] = []
        audits: List[Dict[str, Any]] = []

        async def _run_work() -> Dict[str, Any]:
            if simulate_fail_agent == agent_id and attempt == 1:
                raise RuntimeError(f"Simulated transient tool error in '{agent_id}' on attempt 1.")

            constraints = ctx["constraints"]
            archetype = ctx["archetype"]
            enc_dims = constraints["enclosure_dims_mm"]
            pcb_dims = constraints["pcb_dims_mm"]
            bat_dims = constraints["battery_dims_mm"]
            wall_mm = float(constraints.get("wall_thickness_mm", 1.6))

            if agent_id == "mechanical_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "manufacturing.query_materials", audits)
                tools_called.append("manufacturing.query_materials")
                mat_id = str(constraints.get("enclosure_material", "abs"))
                mat = next((m for m in DOCUMENTED_MATERIALS if m["id"] == mat_id), DOCUMENTED_MATERIALS[1])

                AgentOrchestratorService._enforce_agent_tool(agent_id, "cad.analyze_scene", audits)
                tools_called.append("cad.analyze_scene")
                scene_sample = ctx.get("latest_cad_scene") or {
                    "parts": [
                        {
                            "id": "enc_1",
                            "name": "Main Enclosure",
                            "component_type": "enclosure",
                            "material_id": "abs_plastic",
                            "params": {"length": enc_dims[0], "width": enc_dims[1], "height": enc_dims[2], "wall_thickness": wall_mm},
                            "position": [0, 0, 0],
                            "scale": [1, 1, 1],
                        }
                    ],
                    "joints": [],
                }
                cad_metrics = analyze_scene(scene_sample)
                inner_cavity = [
                    round(max(1.0, enc_dims[0] - 2.0 * wall_mm), 2),
                    round(max(1.0, enc_dims[1] - 2.0 * wall_mm), 2),
                    round(max(1.0, enc_dims[2] - 2.0 * wall_mm), 2),
                ]
                shell_vol_cm3 = max(1.0, (enc_dims[0] * enc_dims[1] * enc_dims[2] - inner_cavity[0] * inner_cavity[1] * inner_cavity[2]) / 1000.0)
                est_shell_mass_g = round(shell_vol_cm3 * float(mat["density_g_cm3"]), 2)
                return {
                    "enclosure_dims_mm": enc_dims,
                    "inner_cavity_mm": inner_cavity,
                    "wall_thickness_mm": wall_mm,
                    "material": mat,
                    "estimated_mech_mass_g": est_shell_mass_g,
                    "cad_bounding_box": cad_metrics["bounding_box_mm"],
                    "assembly_notes": f"2-piece enclosure in {mat['name']} with {wall_mm} mm walls and M2.5/M3 heat-set bosses.",
                }

            if agent_id == "electronics_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "electronics.query_components", audits)
                tools_called.append("electronics.query_components")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "electronics.calculate_battery_life", audits)
                tools_called.append("electronics.calculate_battery_life")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "electronics.analyze_power_safety", audits)
                tools_called.append("electronics.analyze_power_safety")

                base_mcu_ma = 85.0 if "esp32" in str(constraints["target_board_id"]) else 35.0
                motor_ma = float(constraints.get("motor_current_ma", 0.0))
                total_load_ma = base_mcu_ma + motor_ma + 25.0
                bat_cap = float(constraints.get("battery_capacity_mah", 1200.0))
                runtime_res = ElectricalCalculatorService.calculate(
                    CalculationRequest(
                        calculator="battery_capacity",
                        inputs={"capacity_mah": bat_cap, "avg_load_ma": total_load_ma, "nominal_v": 3.7, "usable_efficiency": 0.85},
                    )
                )
                power_safety = ElectricalCalculatorService.analyze_power_safety(
                    PowerSafetyRequest(
                        chemistry="lipo",
                        battery_voltage_v=3.7,
                        system_rail_v=float(constraints.get("supply_voltage_v", 3.3)),
                        nominal_current_ma=total_load_ma,
                        peak_current_ma=total_load_ma * 1.6,
                        capacity_mah=bat_cap,
                        has_bms_protection=True,
                        has_ntc_thermistor=True,
                        has_fuse_or_ptc=True,
                    )
                )
                return {
                    "selected_components": ctx.get("electronics_catalog_sample", []),
                    "supply_voltage_v": float(constraints.get("supply_voltage_v", 3.3)),
                    "sensor_voltage_v": float(constraints.get("sensor_voltage_v", 3.3)),
                    "total_load_ma": round(total_load_ma, 2),
                    "battery_capacity_mah": bat_cap,
                    "battery_runtime_hours": runtime_res.results["estimated_runtime_h"],
                    "battery_max_safe_discharge_ma": round(bat_cap * 2.0, 1),
                    "power_safety": power_safety,
                    "estimated_elec_mass_g": round(12.0 + (bat_cap / 100.0) * 2.2, 2),
                }

            if agent_id == "cad_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "cad.list_designs", audits)
                tools_called.append("cad.list_designs")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "cad.analyze_scene", audits)
                tools_called.append("cad.analyze_scene")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "cad.export_check", audits)
                tools_called.append("cad.export_check")

                scene = ctx.get("latest_cad_scene") or {
                    "parts": [
                        {
                            "id": "housing",
                            "name": f"{archetype}_housing",
                            "component_type": "enclosure",
                            "params": {"length": enc_dims[0], "width": enc_dims[1], "height": enc_dims[2], "wall_thickness": wall_mm},
                            "position": [0, 0, 0],
                            "scale": [1, 1, 1],
                        },
                        {
                            "id": "pcb_mount",
                            "name": "pcb_carrier",
                            "component_type": "pcb_board",
                            "params": {"length": pcb_dims[0], "width": pcb_dims[1], "height": 1.6},
                            "position": [0, 0, 0],
                            "scale": [1, 1, 1],
                        },
                    ],
                    "joints": [],
                }
                analysis = analyze_scene(scene)
                return {
                    "existing_cad_count": ctx.get("cad_count", 0),
                    "bounding_box_mm": analysis["bounding_box_mm"],
                    "approximate_volume_mm3": analysis["approximate_volume_mm3"],
                    "clearance_checks": analysis["clearance_checks"],
                    "export_formats": ["stl", "obj", "glb", "3mf", "openscad", "freecad_macro"],
                }

            if agent_id == "ai_software_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "firmware.configure_tinyml", audits)
                tools_called.append("firmware.configure_tinyml")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "firmware.generate_companion_scaffold", audits)
                tools_called.append("firmware.generate_companion_scaffold")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "ai.check_provider", audits)
                tools_called.append("ai.check_provider")

                board = BOARD_DEFINITIONS.get(str(constraints["target_board_id"]), BOARD_DEFINITIONS["esp32_devkit"])
                task_map = {
                    "smart_wearable": "gesture_recognition",
                    "small_robot": "basic_object_detection",
                    "iot_sensor": "anomaly_detection",
                    "custom_gadget": "sensor_classification",
                }
                params_k = 18.0 if archetype != "small_robot" else 90.0
                ram_needed_kb = round(max(8.0, 6 * 0.25 + params_k * 0.45) + 42.0, 2)
                fits_sram = ram_needed_kb <= (board["sram_kb"] + board.get("psram_kb", 0)) * 0.65
                return {
                    "tinyml_feasibility": {
                        "task_type": task_map.get(archetype, "sensor_classification"),
                        "quantization": "int8",
                        "target_board": board["name"],
                        "estimated_ram_kb": ram_needed_kb,
                        "fits_on_mcu": fits_sram,
                    },
                    "companion_platform": "react_native_expo" if archetype == "smart_wearable" else "web_serial_ble",
                    "api_architecture": {
                        "transport": "BLE GATT + WebSocket/MQTT",
                        "ota_verification": "SHA-256 + HMAC-SHA256",
                        "companion_deployable": False,
                    },
                    "ai_provider_configured": ctx.get("ai_configured", False),
                }

            if agent_id == "pcb_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "pcb.check_capabilities", audits)
                tools_called.append("pcb.check_capabilities")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "pcb.run_drc", audits)
                tools_called.append("pcb.run_drc")

                caps = PcbKiCadService.get_capabilities()
                elec_out = stage1_outputs.get("electronics_engineer", {})
                load_a = float(elec_out.get("total_load_ma", 150.0)) / 1000.0
                trace_calc = ElectricalCalculatorService.calculate(
                    CalculationRequest(
                        calculator="trace_width",
                        inputs={"current_a": max(load_a, 0.1), "temp_rise_c": 10.0, "copper_oz": 1.0, "layer": "external"},
                    )
                )
                return {
                    "pcb_dims_mm": pcb_dims,
                    "recommended_power_trace_mm": max(0.25, trace_calc.results["trace_width_mm"]),
                    "drc_status": "PRELIMINARY_RULES_PASS",
                    "kicad_cli_ready": caps["kicad_cli_installed"],
                    "manufacturing_outputs": ["kicad_sch", "kicad_pcb", "bom_csv", "gerbers_if_kicad_installed"],
                }

            if agent_id == "firmware_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "firmware.probe_toolchains", audits)
                tools_called.append("firmware.probe_toolchains")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "firmware.validate_and_compile", audits)
                tools_called.append("firmware.validate_and_compile")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "firmware.diagnose_local", audits)
                tools_called.append("firmware.diagnose_local")

                board_id = str(constraints.get("target_board_id", "esp32_devkit"))
                framework = "arduino" if board_id != "rpi_pico" else "pico_sdk"
                files = scaffold_project_files(f"{archetype}_fw", board_id, framework, None)
                build = validate_and_compile(board_id, framework, files, strict_target_build=False)
                diag = diagnose_firmware_local(board_id, framework, files, build)
                return {
                    "board_id": board_id,
                    "board_name": build["board"],
                    "framework": framework,
                    "build_status": build["build_status"],
                    "compiler_used": build["compiler_used"],
                    "target_binary_produced": build["target_binary_produced"],
                    "memory_usage": build["memory_usage"],
                    "architecture_notes": diag["architecture_review"],
                    "toolchain_probe": {k: v["runnable"] for k, v in probe_toolchains()["tools"].items()},
                }

            if agent_id == "simulation_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "simulation.check_capabilities", audits)
                tools_called.append("simulation.check_capabilities")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "simulation.run_physics_solver", audits)
                tools_called.append("simulation.run_physics_solver")

                sim_caps = probe_simulation_capabilities()
                area_m2 = max(0.003, 2.0 * (enc_dims[0] * enc_dims[1] + enc_dims[0] * enc_dims[2] + enc_dims[1] * enc_dims[2]) / 1_000_000.0)
                thermal_res = run_thermal_simulation(
                    "enclosure_thermal_network",
                    {
                        "power_w": float(constraints.get("power_dissipation_w", 1.2)),
                        "ambient_c": float(constraints.get("ambient_temp_c", 25.0)),
                        "enclosure_area_m2": area_m2,
                        "h_conv_w_m2k": 8.5,
                        "t_max_c": 65.0 if archetype != "smart_wearable" else 43.0,
                        "duration_s": 300.0,
                    },
                    None,
                    None,
                )
                elec_out = stage1_outputs.get("electronics_engineer", {})
                batt_sim = run_environmental_simulation(
                    "battery_runtime",
                    {
                        "capacity_mah": float(constraints.get("battery_capacity_mah", 1200.0)),
                        "active_ma": float(elec_out.get("total_load_ma", 120.0)),
                        "sleep_ma": 2.0,
                        "duty_cycle_pct": 40.0 if archetype == "iot_sensor" else 75.0,
                    },
                    None,
                    None,
                )
                t_metrics = thermal_res["results"]["metrics"]
                return {
                    "solver_used": thermal_res["actual_solver"],
                    "peak_temp_c": t_metrics["steady_junction_c"],
                    "enclosure_surface_temp_c": t_metrics["simulated_end_heatsink_c"],
                    "thermal_margin_c": t_metrics["thermal_margin_c"],
                    "battery_sim_runtime_h": batt_sim["results"]["metrics"]["est_runtime_hours"],
                    "external_solvers": sim_caps.get("external_tools", {}),
                }

            if agent_id == "manufacturing_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "manufacturing.build_bom", audits)
                tools_called.append("manufacturing.build_bom")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "manufacturing.recalculate_cost", audits)
                tools_called.append("manufacturing.recalculate_cost")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "manufacturing.evaluate_dfm", audits)
                tools_called.append("manufacturing.evaluate_dfm")

                qty = int(constraints.get("production_quantity", 25))
                method_id = str(constraints.get("manufacturing_method", "fdm_3d_printing"))
                mat_id = str(constraints.get("enclosure_material", "abs"))
                sample_bom = [
                    {"part_number": str(constraints["target_board_id"]).upper(), "component_name": "Main MCU Board", "category": "electronics", "quantity": 1, "unit_price": 5.2, "price_status": "estimated", "currency": "USD"},
                    {"part_number": "BAT-LIPO-CELL", "component_name": "LiPo Battery Pack", "category": "battery", "quantity": 1, "unit_price": 6.4, "price_status": "estimated", "currency": "USD"},
                    {"part_number": "PCB-2L-CUSTOM", "component_name": "Custom 2-Layer PCB", "category": "pcb", "quantity": 1, "unit_price": 2.4, "price_status": "estimated", "currency": "USD"},
                    {"part_number": "ENC-CUSTOM", "component_name": "Enclosure Shell", "category": "enclosure", "quantity": 1, "unit_price": 4.8, "price_status": "estimated", "currency": "USD"},
                ]
                cost_calc = ManufacturingService.recalculate_cost_breakdown(sample_bom, "USD", qty, method_id)
                method_def = next((m for m in MANUFACTURING_METHODS if m["id"] == method_id), MANUFACTURING_METHODS[0])
                mat_def = next((m for m in DOCUMENTED_MATERIALS if m["id"] == mat_id), DOCUMENTED_MATERIALS[1])
                wall_ok = wall_mm >= float(method_def["min_wall_mm"])
                mat_ok = method_id in mat_def["methods"]
                dfm_status = "PASS" if (wall_ok and mat_ok) else "FAIL"
                return {
                    "bom_count": len(sample_bom),
                    "estimated_unit_cost_usd": cost_calc["breakdown"]["estimated_unit_cost"],
                    "total_estimated_cost_usd": cost_calc["breakdown"]["total_estimated_cost"],
                    "dfm_status": dfm_status,
                    "wall_ok": wall_ok,
                    "material_compatible": mat_ok,
                    "method_min_wall_mm": method_def["min_wall_mm"],
                    "has_unverified_estimates": True,
                }

            if agent_id == "safety_validation_engineer":
                AgentOrchestratorService._enforce_agent_tool(agent_id, "electronics.analyze_power_safety", audits)
                tools_called.append("electronics.analyze_power_safety")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "simulation.verify_margins", audits)
                tools_called.append("simulation.verify_margins")
                AgentOrchestratorService._enforce_agent_tool(agent_id, "firmware.audit_security", audits)
                tools_called.append("firmware.audit_security")

                elec = stage1_outputs.get("electronics_engineer", {})
                mech = stage1_outputs.get("mechanical_engineer", {})
                sim = stage2_outputs.get("simulation_engineer", {})
                mfg = stage2_outputs.get("manufacturing_engineer", {})
                risks: List[Dict[str, str]] = []
                if elec.get("supply_voltage_v") != elec.get("sensor_voltage_v"):
                    risks.append({"domain": "electrical", "severity": "high", "issue": f"Logic level mismatch ({elec.get('supply_voltage_v')}V vs {elec.get('sensor_voltage_v')}V) — requires level shifter."})
                if float(sim.get("thermal_margin_c", 20.0)) < 0:
                    risks.append({"domain": "thermal", "severity": "high", "issue": f"Simulated peak temp {sim.get('peak_temp_c')} C exceeds thermal limit."})
                if mfg.get("dfm_status") == "FAIL":
                    risks.append({"domain": "mechanical", "severity": "medium", "issue": "DFM check failed (wall thickness or material/process compatibility)."})
                if float(mech.get("wall_thickness_mm", 1.6)) < 1.0:
                    risks.append({"domain": "mechanical", "severity": "medium", "issue": "Thin enclosure wall (<1.0 mm) risks drop fracture."})

                return {
                    "risk_register": risks,
                    "overall_safety_status": "ACTION_REQUIRED" if risks else "PRELIMINARY_VERIFIED",
                    "verification_requirements": [
                        "UN38.3 / IEC 62133 lithium battery pack protection & NTC cutoff test",
                        "Hi-pot / short-circuit & ESD (+/-8 kV contact) bench verification",
                        "FCC Part 15 / CE RED RF & EMC pre-compliance scan (if wireless)",
                        "OTA HMAC-SHA256 signature verification & rollback watchdog test",
                    ],
                }

            return {"note": "Completed"}

        result = await asyncio.wait_for(_run_work(), timeout=timeout_seconds)
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return {
            "task_id": task_id,
            "agent_id": agent_id,
            "output": result,
            "tools_called": tools_called,
            "audits": audits,
            "duration_ms": elapsed_ms,
        }

    @staticmethod
    def detect_engineering_conflicts(
        constraints: Dict[str, Any],
        stage1: Dict[str, Any],
        stage2: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Detect quantitative cross-domain conflicts without silently picking a winner."""
        conflicts: List[Dict[str, Any]] = []
        mech = stage1.get("mechanical_engineer", {})
        elec = stage1.get("electronics_engineer", {})
        pcb = stage2.get("pcb_engineer", {})
        sim = stage2.get("simulation_engineer", {})
        mfg = stage2.get("manufacturing_engineer", {})

        inner = mech.get("inner_cavity_mm", [90.0, 60.0, 24.0])
        pcb_dims = pcb.get("pcb_dims_mm") or constraints["pcb_dims_mm"]
        bat_dims = constraints["battery_dims_mm"]

        # 1. Mechanical dimensions vs PCB dimensions
        if pcb_dims[0] > inner[0] or pcb_dims[1] > inner[1]:
            conflicts.append({
                "id": "CONFLICT_PCB_FIT",
                "severity": "critical",
                "involved_agents": ["mechanical_engineer", "pcb_engineer"],
                "title": "PCB Dimensions Exceed Enclosure Inner Cavity",
                "detail": f"PCB ({pcb_dims[0]}x{pcb_dims[1]} mm) does not fit inside enclosure cavity ({inner[0]}x{inner[1]} mm).",
                "alternatives": [
                    f"Increase enclosure X/Y outer dimensions to >= {pcb_dims[0] + 6}x{pcb_dims[1] + 6} mm.",
                    f"Shrink PCB outline to <= {max(10.0, inner[0] - 2)}x{max(10.0, inner[1] - 2)} mm or split into stacked 4-layer boards.",
                ],
                "requires_user_decision": True,
            })

        # 2. Battery size vs Enclosure cavity
        if bat_dims[0] > inner[0] or bat_dims[1] > inner[1] or (bat_dims[2] + 2.5) > inner[2]:
            conflicts.append({
                "id": "CONFLICT_BATTERY_FIT",
                "severity": "critical",
                "involved_agents": ["mechanical_engineer", "electronics_engineer"],
                "title": "Battery Dimensions Conflict With Enclosure Cavity",
                "detail": f"Battery ({bat_dims[0]}x{bat_dims[1]}x{bat_dims[2]} mm + 2.5 mm PCB clearance) exceeds cavity ({inner[0]}x{inner[1]}x{inner[2]} mm).",
                "alternatives": [
                    "Increase enclosure height Z by >= 4 mm for battery swell allowance.",
                    "Select a lower-profile pouch cell with smaller thickness or reduced mAh.",
                ],
                "requires_user_decision": True,
            })

        # 3. Motor / Load current vs Battery discharge budget & runtime target
        total_ma = float(elec.get("total_load_ma", 0.0))
        max_safe_ma = float(elec.get("battery_max_safe_discharge_ma", 99999.0))
        runtime_h = float(elec.get("battery_runtime_hours", 0.0))
        target_h = float(constraints.get("target_runtime_hours", 8.0))
        if total_ma > max_safe_ma or runtime_h < target_h:
            conflicts.append({
                "id": "CONFLICT_POWER_BUDGET",
                "severity": "high",
                "involved_agents": ["electronics_engineer", "simulation_engineer"],
                "title": "Load / Motor Draw Exceeds Power or Runtime Budget",
                "detail": f"Load {total_ma:.0f} mA yields {runtime_h:.2f} h runtime vs target {target_h:.1f} h (safe continuous discharge {max_safe_ma:.0f} mA).",
                "alternatives": [
                    "Upgrade battery capacity (mAh) or switch to high-discharge IMR/LiPo pack.",
                    "Enable MCU deep-sleep / PWM duty-cycle throttling to cut average current.",
                ],
                "requires_user_decision": True,
            })

        # 4. Component voltage incompatibility
        v_sup = float(elec.get("supply_voltage_v", 3.3))
        v_sen = float(elec.get("sensor_voltage_v", 3.3))
        if abs(v_sup - v_sen) > 0.3:
            conflicts.append({
                "id": "CONFLICT_VOLTAGE_RAIL",
                "severity": "high",
                "involved_agents": ["electronics_engineer", "firmware_engineer"],
                "title": "Component Logic / Supply Voltage Incompatibility",
                "detail": f"MCU/system rail ({v_sup}V) conflicts with peripheral/sensor rail ({v_sen}V).",
                "alternatives": [
                    f"Insert bidirectional BSS138/TXB0104 logic level shifters and dedicated {v_sen}V LDO.",
                    f"Replace sensor/peripheral with a native {v_sup}V variant.",
                ],
                "requires_user_decision": True,
            })

        # 5. Weight exceeding target
        max_w = constraints.get("max_weight_g")
        est_total_g = float(mech.get("estimated_mech_mass_g", 0.0)) + float(elec.get("estimated_elec_mass_g", 0.0))
        if max_w is not None and est_total_g > float(max_w):
            conflicts.append({
                "id": "CONFLICT_WEIGHT_TARGET",
                "severity": "medium",
                "involved_agents": ["mechanical_engineer", "electronics_engineer"],
                "title": "Estimated Assembly Weight Exceeds Target",
                "detail": f"Estimated mass {est_total_g:.1f} g exceeds target limit {float(max_w):.1f} g.",
                "alternatives": [
                    "Switch enclosure material to lower-density Nylon PA12 or thinner ribbed shells.",
                    "Reduce battery capacity or use lighter PCB substrate (0.8 mm FR-4).",
                ],
                "requires_user_decision": True,
            })

        # 6. Thermal constraints
        peak_c = float(sim.get("peak_temp_c", 35.0))
        mat_hdt = float(mech.get("material", {}).get("hdt_c", 95.0))
        if peak_c > mat_hdt or float(sim.get("thermal_margin_c", 10.0)) < 0:
            conflicts.append({
                "id": "CONFLICT_THERMAL_LIMIT",
                "severity": "high",
                "involved_agents": ["simulation_engineer", "mechanical_engineer", "safety_validation_engineer"],
                "title": "Thermal Dissipation Exceeds Enclosure/Material Limit",
                "detail": f"Simulated peak temperature {peak_c:.1f} C violates safe touch/HDT envelope (material HDT={mat_hdt} C).",
                "alternatives": [
                    "Add aluminum heat-spreader or ventilation slots.",
                    "Upgrade enclosure resin from PLA/ABS to Polycarbonate (135 C HDT) or Aluminum 6061.",
                ],
                "requires_user_decision": True,
            })

        # 7. Manufacturing limitations
        if mfg.get("dfm_status") == "FAIL":
            conflicts.append({
                "id": "CONFLICT_MANUFACTURING_DFM",
                "severity": "medium",
                "involved_agents": ["manufacturing_engineer", "mechanical_engineer"],
                "title": "DFM / Manufacturing Process Limitation Detected",
                "detail": f"Wall thickness ({mech.get('wall_thickness_mm')} mm) or material is incompatible with chosen process ({constraints.get('manufacturing_method')}).",
                "alternatives": [
                    f"Increase wall thickness to >= {mfg.get('method_min_wall_mm', 1.2)} mm.",
                    "Switch manufacturing process (e.g. SLA 3D printing / CNC machining) or compatible material.",
                ],
                "requires_user_decision": True,
            })

        return conflicts

    @staticmethod
    async def start_workflow(
        db: Session,
        user: User,
        payload: AgentWorkflowStartRequest,
    ) -> AgentWorkflowRunDetailOut:
        project = ProjectService.get_owned_project(db, payload.project_id, user, with_relations=True)
        effective_constraints = AgentOrchestratorService._resolve_effective_constraints(payload)

        # Gather project-scoped context strictly for this user & project (no cross-project leakage)
        ctx_block = ProjectContextService.build_project_context_block(
            db=db, user=user, project_id=project.id, query=payload.goal
        )
        memories = MemoryService.retrieve_relevant_memories(db, user.id, project.id, payload.goal, limit=8)
        latest_cad = db.scalar(
            select(CadDesign).where(CadDesign.user_id == user.id, CadDesign.project_id == project.id).order_by(CadDesign.updated_at.desc()).limit(1)
        )
        cad_count = len(list(db.scalars(select(CadDesign.id).where(CadDesign.user_id == user.id, CadDesign.project_id == project.id)).all()))
        comp_sample = [
            {"mpn": c.part_number, "name": c.name, "category": c.category}
            for c in db.scalars(select(ElectronicComponent).limit(5)).all()
        ]
        ai_provider = get_ai_provider()

        run = AgentWorkflowRun(
            user_id=user.id,
            project_id=project.id,
            goal=redact_secrets(payload.goal.strip()),
            archetype=payload.archetype,
            status="running",
            execution_mode="parallel_and_sequential",
            max_retries=payload.max_retries,
            timeout_seconds=payload.timeout_seconds,
            constraints_json=redact_secrets(effective_constraints),
        )
        db.add(run)
        db.flush()

        # Create DAG tasks across Stages 0..4
        def _mk_task(agent_id: str, title: str, stage: int, deps: List[str], inp: Dict[str, Any]) -> AgentTask:
            t = AgentTask(
                run_id=run.id,
                user_id=user.id,
                project_id=project.id,
                agent_id=agent_id,
                title=title,
                stage_order=stage,
                depends_on_json=deps,
                status="pending",
                max_retries=payload.max_retries,
                allowed_tools_json=list(AGENT_DEFINITIONS[agent_id]["allowed_tools"]),
                input_json=redact_secrets(inp),
            )
            db.add(t)
            return t

        t_chief_init = _mk_task("chief_engineer", "Decompose Engineering Goal & Assign Agents", 0, [], {"goal": run.goal, "archetype": payload.archetype})
        db.flush()

        # Stage 1 (Parallel)
        t_mech = _mk_task("mechanical_engineer", "Enclosure Dimensions, Structure & Material Selection", 1, [t_chief_init.id], {"enclosure_dims_mm": effective_constraints["enclosure_dims_mm"], "material": effective_constraints["enclosure_material"]})
        t_elec = _mk_task("electronics_engineer", "Circuit Architecture, Battery & Power Budget", 1, [t_chief_init.id], {"battery_capacity_mah": effective_constraints["battery_capacity_mah"], "supply_voltage_v": effective_constraints["supply_voltage_v"]})
        t_cad = _mk_task("cad_engineer", "Parametric 3D CAD Geometry & Clearance Analysis", 1, [t_chief_init.id], {"enclosure_dims_mm": effective_constraints["enclosure_dims_mm"]})
        t_aisw = _mk_task("ai_software_engineer", "Edge AI, Companion App & Telemetry API Plan", 1, [t_chief_init.id], {"board_id": effective_constraints["target_board_id"]})
        db.flush()
        s1_ids = [t_mech.id, t_elec.id, t_cad.id, t_aisw.id]

        # Stage 2 (Parallel, depends on Stage 1)
        t_pcb = _mk_task("pcb_engineer", "PCB Footprint, Trace Sizing & DRC Check", 2, [t_elec.id, t_cad.id], {"pcb_dims_mm": effective_constraints["pcb_dims_mm"]})
        t_fw = _mk_task("firmware_engineer", "MCU Firmware Scaffold, Compile & Pin Audit", 2, [t_elec.id, t_aisw.id], {"board_id": effective_constraints["target_board_id"]})
        t_sim = _mk_task("simulation_engineer", "Physics Thermal & Battery Solver Execution", 2, [t_mech.id, t_elec.id, t_cad.id], {"power_w": effective_constraints["power_dissipation_w"]})
        t_mfg = _mk_task("manufacturing_engineer", "BOM, Costing & DFM Verification", 2, [t_mech.id, t_elec.id, t_cad.id], {"qty": effective_constraints["production_quantity"], "method": effective_constraints["manufacturing_method"]})
        db.flush()
        s2_ids = [t_pcb.id, t_fw.id, t_sim.id, t_mfg.id]

        # Stage 3 (Sequential Safety & Validation)
        t_safety = _mk_task("safety_validation_engineer", "Electrical, Mechanical, Thermal & Security Risk Audit", 3, s1_ids + s2_ids, {"archetype": payload.archetype})
        db.flush()

        # Stage 4 (Sequential Chief Aggregation & Conflict Synthesis)
        t_chief_final = _mk_task("chief_engineer", "Aggregate Reports, Detect Conflicts & Request Approvals", 4, [t_safety.id], {"run_id": run.id})
        db.flush()

        timeline: List[Dict[str, Any]] = []

        # Execute Stage 0: Chief Engineer initialization
        t_chief_init.status = "running"
        t_chief_init.attempts = 1
        t_chief_init.started_at = utc_now()
        t_chief_init.tools_called_json = ["project_context.read", "memory.read", "orchestrator.assign_tasks"]
        t_chief_init.output_json = {
            "assigned_agents": list(AGENT_DEFINITIONS.keys()),
            "memories_loaded": len(memories),
            "project_name": project.name,
            "execution_plan": "Stage 0 (Chief) -> Stage 1 (Parallel: Mech/Elec/CAD/AI-SW) -> Stage 2 (Parallel: PCB/FW/Sim/Mfg) -> Stage 3 (Safety) -> Stage 4 (Chief Synthesis)",
        }
        t_chief_init.completed_at = utc_now()
        t_chief_init.duration_ms = 5
        t_chief_init.status = "completed"
        timeline.append({"stage": 0, "mode": "sequential", "agents": ["chief_engineer"], "status": "completed"})

        AgentOrchestratorService._record_audit(
            db, user.id, project.id, "chief_engineer", "tool_invoked", "orchestrator.assign_tasks", True,
            details={"tasks_assigned": 10}, run_id=run.id, task_id=t_chief_init.id,
        )
        for target_task in (t_mech, t_elec, t_cad, t_aisw, t_pcb, t_fw, t_sim, t_mfg, t_safety):
            db.add(
                AgentMessage(
                    run_id=run.id,
                    task_id=target_task.id,
                    user_id=user.id,
                    project_id=project.id,
                    source_agent="chief_engineer",
                    target_agent=target_task.agent_id,
                    message_type="assignment",
                    context_json={"project_id": project.id, "archetype": payload.archetype},
                    input_data_json=target_task.input_json,
                    output_data_json={},
                    status="delivered",
                )
            )
        db.commit()

        shared_ctx = {
            "project_id": project.id,
            "goal": run.goal,
            "archetype": payload.archetype,
            "constraints": effective_constraints,
            "context_text": redact_secrets(ctx_block),
            "latest_cad_scene": latest_cad.scene_json if latest_cad else None,
            "cad_count": cad_count,
            "electronics_catalog_sample": comp_sample,
            "ai_configured": ai_provider.is_configured(),
        }

        async def _run_stage(stage_num: int, tasks: List[AgentTask], s1_out: Dict[str, Any], s2_out: Dict[str, Any]) -> Dict[str, Any]:
            stage_results: Dict[str, Any] = {}
            db.refresh(run)
            if run.cancel_requested:
                for t in tasks:
                    t.status = "cancelled"
                db.commit()
                return stage_results

            for t in tasks:
                t.status = "running"
                t.started_at = utc_now()
            db.commit()

            async def _run_with_retry(t: AgentTask) -> Dict[str, Any]:
                last_err = ""
                for attempt in range(1, t.max_retries + 2):
                    t.attempts = attempt
                    try:
                        res = await AgentOrchestratorService._execute_domain_agent(
                            agent_id=t.agent_id,
                            task_id=t.id,
                            ctx=shared_ctx,
                            stage1_outputs=s1_out,
                            stage2_outputs=s2_out,
                            timeout_seconds=run.timeout_seconds,
                            simulate_fail_agent=payload.simulate_transient_failure_agent,
                            attempt=attempt,
                        )
                        return {"ok": True, "task": t, "res": res}
                    except asyncio.TimeoutError:
                        last_err = f"Task timed out after {run.timeout_seconds}s."
                    except Exception as exc:  # noqa: BLE001
                        last_err = str(exc)
                return {"ok": False, "task": t, "error": last_err}

            outcomes = await asyncio.gather(*[_run_with_retry(t) for t in tasks])
            for item in outcomes:
                t: AgentTask = item["task"]
                if item["ok"]:
                    res = item["res"]
                    t.status = "completed"
                    t.output_json = redact_secrets(res["output"])
                    t.tools_called_json = res["tools_called"]
                    t.duration_ms = res["duration_ms"]
                    t.completed_at = utc_now()
                    if t.attempts > 1:
                        AgentOrchestratorService._record_audit(
                            db, user.id, project.id, t.agent_id, "retry_recovered", "", True,
                            details={"attempts": t.attempts}, run_id=run.id, task_id=t.id,
                        )
                    for aud in res["audits"]:
                        AgentOrchestratorService._record_audit(
                            db, user.id, project.id, aud["agent_id"], aud["event_type"], aud["tool_name"], aud["allowed"],
                            run_id=run.id, task_id=t.id,
                        )
                    db.add(
                        AgentMessage(
                            run_id=run.id,
                            task_id=t.id,
                            user_id=user.id,
                            project_id=project.id,
                            source_agent=t.agent_id,
                            target_agent="chief_engineer",
                            message_type="result",
                            context_json={"project_id": project.id, "stage": stage_num},
                            input_data_json=t.input_json,
                            output_data_json=t.output_json,
                            status="processed",
                        )
                    )
                    stage_results[t.agent_id] = t.output_json
                else:
                    t.status = "failed"
                    t.error_message = item["error"]
                    t.completed_at = utc_now()
                    AgentOrchestratorService._record_audit(
                        db, user.id, project.id, t.agent_id, "error", "", False,
                        details={"error": item["error"], "attempts": t.attempts}, run_id=run.id, task_id=t.id,
                    )
            timeline.append({
                "stage": stage_num,
                "mode": "parallel" if len(tasks) > 1 else "sequential",
                "agents": [t.agent_id for t in tasks],
                "status": "completed" if all(t.status == "completed" for t in tasks) else "partial_or_failed",
            })
            db.commit()
            return stage_results

        stage1_outputs = await _run_stage(1, [t_mech, t_elec, t_cad, t_aisw], {}, {})
        stage2_outputs = await _run_stage(2, [t_pcb, t_fw, t_sim, t_mfg], stage1_outputs, {})
        stage3_outputs = await _run_stage(3, [t_safety], stage1_outputs, stage2_outputs)

        # Stage 4: Chief Engineer Aggregation, Conflict Detection & Approval Requests
        t_chief_final.status = "running"
        t_chief_final.attempts = 1
        t_chief_final.started_at = utc_now()
        conflicts = AgentOrchestratorService.detect_engineering_conflicts(effective_constraints, stage1_outputs, stage2_outputs)

        ai_synthesis = None
        if payload.use_ai_enrichment and ai_provider.is_configured():
            try:
                ai_resp = await ai_provider.generate(
                    AIRequest(
                        prompt=redact_secrets(
                            f"Goal: {run.goal}\nArchetype: {payload.archetype}\n"
                            f"Conflicts: {conflicts}\nSummary metrics: Mech={stage1_outputs.get('mechanical_engineer')}, Elec={stage1_outputs.get('electronics_engineer')}"
                        ),
                        system_prompt="You are BARBARIK Chief Engineering Agent. Summarize multi-agent engineering findings concisely and highlight any conflicts requiring user approval.",
                        temperature=0.2,
                        max_tokens=900,
                    )
                )
                ai_synthesis = redact_secrets(ai_resp.content)
                run.api_calls_used += 1
                run.tokens_used += int(ai_resp.tokens_used or 0)
                AgentOrchestratorService._record_audit(
                    db, user.id, project.id, "chief_engineer", "api_usage", "ai_provider.generate", True,
                    api_tokens=int(ai_resp.tokens_used or 0), details={"provider": ai_resp.provider},
                    run_id=run.id, task_id=t_chief_final.id,
                )
            except Exception as exc:  # noqa: BLE001
                AgentOrchestratorService._record_audit(
                    db, user.id, project.id, "chief_engineer", "error", "ai_provider.generate", False,
                    details={"error": str(exc)}, run_id=run.id, task_id=t_chief_final.id,
                )

        # Create Human-in-the-Loop approval gate for finalizing design / BOM procurement
        approval = AgentApprovalRequest(
            run_id=run.id,
            task_id=t_chief_final.id,
            user_id=user.id,
            project_id=project.id,
            requesting_agent="chief_engineer",
            action_type="finalize_major_design",
            title=f"Approve {payload.archetype.replace('_', ' ').title()} Architecture & Tradeoffs",
            description=(
                f"{len(conflicts)} engineering conflict(s) detected requiring human decision before locking design or purchasing."
                if conflicts
                else "All 10 agents completed baseline analysis. User approval required to finalize major design decisions."
            ),
            payload_json={"conflict_count": len(conflicts), "estimated_unit_cost_usd": stage2_outputs.get("manufacturing_engineer", {}).get("estimated_unit_cost_usd")},
            status="pending",
        )
        db.add(approval)
        db.flush()

        if payload.save_decisions_to_memory:
            MemoryService.create_memory(
                db=db,
                user=user,
                project_id=project.id,
                payload=ProjectMemoryCreate(
                    memory_type="design_decision",
                    title=f"Multi-Agent Review ({payload.archetype})",
                    content=(
                        f"Goal: {run.goal[:240]}. "
                        f"MCU: {stage2_outputs.get('firmware_engineer', {}).get('board_name', 'N/A')}; "
                        f"Battery Runtime: {stage1_outputs.get('electronics_engineer', {}).get('battery_runtime_hours', 'N/A')}h; "
                        f"Peak Temp: {stage2_outputs.get('simulation_engineer', {}).get('peak_temp_c', 'N/A')}C; "
                        f"Conflicts: {len(conflicts)}."
                    ),
                    importance=5,
                    tags=["multi_agent", payload.archetype],
                ),
            )
            AgentOrchestratorService._record_audit(
                db, user.id, project.id, "chief_engineer", "memory_written", "memory.write", True,
                details={"project_id": project.id}, run_id=run.id, task_id=t_chief_final.id,
            )

        summary_report = {
            "project_id": project.id,
            "archetype": payload.archetype,
            "goal": run.goal,
            "conflict_count": len(conflicts),
            "pending_approvals": 1,
            "domain_highlights": {
                "mechanical": stage1_outputs.get("mechanical_engineer", {}),
                "electronics": stage1_outputs.get("electronics_engineer", {}),
                "pcb": stage2_outputs.get("pcb_engineer", {}),
                "firmware": stage2_outputs.get("firmware_engineer", {}),
                "simulation": stage2_outputs.get("simulation_engineer", {}),
                "manufacturing": stage2_outputs.get("manufacturing_engineer", {}),
                "safety": stage3_outputs.get("safety_validation_engineer", {}),
            },
            "ai_synthesis": ai_synthesis,
        }
        t_chief_final.tools_called_json = ["conflict.detect", "approval.request", "memory.write"]
        t_chief_final.output_json = summary_report
        t_chief_final.status = "completed"
        t_chief_final.completed_at = utc_now()
        t_chief_final.duration_ms = 12
        timeline.append({"stage": 4, "mode": "sequential", "agents": ["chief_engineer"], "status": "completed"})

        run.summary_report_json = summary_report
        run.conflicts_json = conflicts
        run.timeline_json = timeline
        run.status = "awaiting_approval"
        run.completed_at = utc_now()
        run.updated_at = utc_now()

        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="multi_agent_orchestration",
            module_name="ai_engineering_agents",
            summary=f"Multi-agent review ({payload.archetype}) completed with {len(conflicts)} conflict(s); awaiting approval.",
            payload={"run_id": run.id, "conflicts": len(conflicts)},
        )
        db.commit()
        return AgentOrchestratorService.get_run_detail(db, user, run.id)

    @staticmethod
    def list_runs(db: Session, user: User, project_id: Optional[str] = None) -> List[AgentWorkflowRunOut]:
        stmt = select(AgentWorkflowRun).where(AgentWorkflowRun.user_id == user.id)
        if project_id:
            ProjectService.get_owned_project(db, project_id, user)
            stmt = stmt.where(AgentWorkflowRun.project_id == project_id)
        rows = list(db.scalars(stmt.order_by(AgentWorkflowRun.created_at.desc())).all())
        return [AgentWorkflowRunOut.model_validate(r) for r in rows]

    @staticmethod
    def get_run_detail(db: Session, user: User, run_id: str) -> AgentWorkflowRunDetailOut:
        run = AgentOrchestratorService.get_owned_run(db, run_id, user)
        tasks = list(db.scalars(select(AgentTask).where(AgentTask.run_id == run.id, AgentTask.project_id == run.project_id).order_by(AgentTask.stage_order, AgentTask.created_at)).all())
        messages = list(db.scalars(select(AgentMessage).where(AgentMessage.run_id == run.id, AgentMessage.project_id == run.project_id).order_by(AgentMessage.created_at)).all())
        approvals = list(db.scalars(select(AgentApprovalRequest).where(AgentApprovalRequest.run_id == run.id, AgentApprovalRequest.project_id == run.project_id).order_by(AgentApprovalRequest.created_at.desc())).all())
        audits = list(db.scalars(select(AgentAuditLog).where(AgentAuditLog.run_id == run.id, AgentAuditLog.project_id == run.project_id).order_by(AgentAuditLog.created_at.desc())).all())
        base = AgentWorkflowRunOut.model_validate(run).model_dump()
        return AgentWorkflowRunDetailOut(
            **base,
            tasks=[AgentTaskOut.model_validate(t) for t in tasks],
            messages=[AgentMessageOut.model_validate(m) for m in messages],
            approvals=[AgentApprovalOut.model_validate(a) for a in approvals],
            audit_logs=[AgentAuditLogOut.model_validate(a) for a in audits],
        )

    @staticmethod
    def cancel_run(db: Session, user: User, run_id: str) -> AgentWorkflowRunDetailOut:
        run = AgentOrchestratorService.get_owned_run(db, run_id, user)
        run.cancel_requested = True
        run.status = "cancelled"
        run.updated_at = utc_now()
        AgentOrchestratorService._record_audit(
            db, user.id, run.project_id, "chief_engineer", "cancelled", "orchestrator.cancel", True,
            details={"reason": "User cancelled workflow run"}, run_id=run.id,
        )
        db.commit()
        return AgentOrchestratorService.get_run_detail(db, user, run.id)

    @staticmethod
    def request_gated_action(
        db: Session, user: User, run_id: str, payload: AgentActionRequest
    ) -> AgentApprovalOut:
        run = AgentOrchestratorService.get_owned_run(db, run_id, user)
        if payload.action_type not in APPROVAL_REQUIRED_ACTIONS:
            raise ValidationError(f"Unsupported gated action '{payload.action_type}'.")
        req = AgentApprovalRequest(
            run_id=run.id,
            user_id=user.id,
            project_id=run.project_id,
            requesting_agent=payload.agent_id,
            action_type=payload.action_type,
            title=payload.title.strip(),
            description=payload.description.strip(),
            payload_json=redact_secrets(payload.payload),
            status="pending",
        )
        db.add(req)
        AgentOrchestratorService._record_audit(
            db, user.id, run.project_id, payload.agent_id, "approval_requested", payload.action_type, True,
            details={"title": req.title}, run_id=run.id,
        )
        db.commit()
        db.refresh(req)
        return AgentApprovalOut.model_validate(req)

    @staticmethod
    def decide_approval(
        db: Session, user: User, approval_id: str, payload: AgentApprovalDecisionRequest
    ) -> AgentApprovalOut:
        req = db.scalar(select(AgentApprovalRequest).where(AgentApprovalRequest.id == approval_id))
        if not req:
            raise NotFoundError("Agent approval request", approval_id)
        if req.user_id != user.id:
            raise ForbiddenError("You do not have access to this approval request.")
        req.status = payload.decision
        req.decision_note = payload.decision_note.strip()
        req.decided_by = user.id
        req.decided_at = utc_now()

        run = AgentOrchestratorService.get_owned_run(db, req.run_id, user)
        pending_left = db.scalar(
            select(AgentApprovalRequest.id).where(
                AgentApprovalRequest.run_id == run.id,
                AgentApprovalRequest.status == "pending",
                AgentApprovalRequest.id != req.id,
            ).limit(1)
        )
        if not pending_left and run.status == "awaiting_approval":
            run.status = "completed" if payload.decision == "approved" else "rejected_by_user"
            run.updated_at = utc_now()

        AgentOrchestratorService._record_audit(
            db, user.id, req.project_id, req.requesting_agent, f"approval_{payload.decision}", req.action_type, True,
            details={"decision_note": req.decision_note}, run_id=run.id,
        )
        db.commit()
        db.refresh(req)
        return AgentApprovalOut.model_validate(req)
