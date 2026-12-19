import json
import re
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, ServiceUnavailableError
from app.db.base import utc_now
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.models.electronics import CircuitDesign
from app.models.user import User
from app.schemas.electronics import (
    CircuitCreate,
    CircuitGenerateRequest,
    CircuitListResponse,
    CircuitOut,
    CircuitUpdate,
    WiringDiagramRequest,
)
from app.services.electronics_library_service import ElectronicsLibraryService
from app.services.project_context_service import ProjectContextService
from app.services.project_service import ProjectService


def _default_schematic() -> Dict[str, Any]:
    return {
        "nodes": [
            {
                "id": "u1",
                "refdes": "U1",
                "name": "ESP32-DevKitC Wi-Fi/BLE",
                "category": "dev_board",
                "symbol_type": "dev_board",
                "value": "ESP32-WROOM-32E",
                "package": "DIP-38",
                "footprint": "Module:ESP32-WROOM-32",
                "x": 160,
                "y": 140,
                "rotation": 0,
                "pins": [
                    {"pin": "3V3", "name": "3V3", "type": "power_out", "voltage": "3.3V"},
                    {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
                    {"pin": "GPIO21", "name": "I2C_SDA", "type": "bidirectional", "voltage": "3.3V"},
                    {"pin": "GPIO22", "name": "I2C_SCL", "type": "bidirectional", "voltage": "3.3V"},
                ],
                "ratings": {"logic_v": 3.3},
            },
            {
                "id": "u2",
                "refdes": "U2",
                "name": "BME280 Sensor",
                "category": "sensor",
                "symbol_type": "sensor",
                "value": "BME280",
                "package": "LGA-8",
                "footprint": "Package_LGA:Bosch_LGA-8_2.5x2.5mm_P0.65mm_ClockwisePinNumbering",
                "x": 440,
                "y": 140,
                "rotation": 0,
                "pins": [
                    {"pin": "VDD", "name": "VCC", "type": "power_in", "voltage": "3.3V"},
                    {"pin": "GND", "name": "GND", "type": "power_in", "voltage": "0V"},
                    {"pin": "SDI", "name": "SDA", "type": "bidirectional", "voltage": "3.3V"},
                    {"pin": "SCK", "name": "SCL", "type": "input", "voltage": "3.3V"},
                ],
                "ratings": {"v_dd_max_v": 3.6},
            },
        ],
        "wires": [
            {"id": "w1", "from_node": "u1", "from_pin": "3V3", "to_node": "u2", "to_pin": "VDD", "net_name": "+3V3", "signal_type": "power", "voltage_v": 3.3},
            {"id": "w2", "from_node": "u1", "from_pin": "GND", "to_node": "u2", "to_pin": "GND", "net_name": "GND", "signal_type": "ground", "voltage_v": 0.0},
            {"id": "w3", "from_node": "u1", "from_pin": "GPIO21", "to_node": "u2", "to_pin": "SDI", "net_name": "I2C_SDA", "signal_type": "i2c", "voltage_v": 3.3},
            {"id": "w4", "from_node": "u1", "from_pin": "GPIO22", "to_node": "u2", "to_pin": "SCK", "net_name": "I2C_SCL", "signal_type": "i2c", "voltage_v": 3.3},
        ],
        "notes": "Baseline 3.3V I2C sensor node. Add 4.7 kOhm I2C pull-up resistors and 100 nF decoupling capacitors before PCB layout.",
    }


def _default_pcb() -> Dict[str, Any]:
    return {
        "board_outline_mm": {"width": 65.0, "height": 45.0, "corner_radius": 2.0},
        "layers": 2,
        "stackup": ["F.Cu (1 oz)", "FR-4 Core (1.6 mm)", "B.Cu (1 oz)"],
        "design_rules": {
            "min_clearance_mm": 0.2,
            "min_track_width_mm": 0.25,
            "min_via_diameter_mm": 0.6,
            "min_via_drill_mm": 0.3,
        },
        "placements": [],
        "tracks": [],
        "zones": [{"net": "GND", "layer": "B.Cu", "note": "Suggested ground reference plane"}],
        "diff_pairs": [],
        "routing_status": "unrouted_ratsnest",
    }


def _extract_voltage_num(voltage_str: object) -> Optional[float]:
    if voltage_str is None:
        return None
    m = re.findall(r"(\d+(?:\.\d+)?)\s*v", str(voltage_str).lower())
    if not m:
        return None
    return max(float(x) for x in m)


def _extract_json_dict(raw: str) -> Dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw)
    cand = fenced.group(1) if fenced else None
    if cand is None:
        m = re.search(r"\{[\s\S]*\}", raw)
        cand = m.group(0) if m else None
    if not cand:
        return {}
    try:
        obj = json.loads(cand)
        return obj if isinstance(obj, dict) else {}
    except ValueError:
        return {}


class ElectronicsStudioService:
    """Manages schematics, pin validation / ERC, AI circuit synthesis & wiring diagrams."""

    @staticmethod
    def get_owned_circuit(db: Session, circuit_id: str, user: User) -> CircuitDesign:
        rec = db.scalar(select(CircuitDesign).where(CircuitDesign.id == circuit_id))
        if rec is None:
            raise NotFoundError("CircuitDesign", circuit_id)
        if rec.user_id != user.id:
            raise ForbiddenError("You do not have access to this circuit design.")
        return rec

    @staticmethod
    def _sync_project(db: Session, user: User, circuit: CircuitDesign) -> None:
        if not circuit.project_id:
            return
        proj = ProjectService.get_owned_project(db, circuit.project_id, user)
        proj.electronics_json = {
            **proj.electronics_json,
            "active_circuit_id": circuit.id,
            "active_circuit_name": circuit.name,
            "version": circuit.version,
            "erc_drc": circuit.erc_drc_json,
            "power_safety": circuit.power_safety_json,
            "updated_at": utc_now().isoformat(),
        }
        proj.updated_at = utc_now()

    @staticmethod
    def list_circuits(
        db: Session,
        user: User,
        project_id: Optional[str] = None,
    ) -> CircuitListResponse:
        stmt = select(CircuitDesign).where(CircuitDesign.user_id == user.id)
        if project_id:
            ProjectService.get_owned_project(db, project_id, user)
            stmt = stmt.where(CircuitDesign.project_id == project_id)
        stmt = stmt.order_by(CircuitDesign.updated_at.desc())
        rows = list(db.scalars(stmt).all())
        return CircuitListResponse(items=[CircuitOut.model_validate(r) for r in rows], total=len(rows))

    @staticmethod
    def create_circuit(db: Session, user: User, payload: CircuitCreate) -> CircuitOut:
        if payload.project_id:
            ProjectService.get_owned_project(db, payload.project_id, user)
        sch = payload.schematic_json if payload.schematic_json.get("nodes") else _default_schematic()
        pcb = payload.pcb_json if payload.pcb_json.get("board_outline_mm") else _default_pcb()

        rec = CircuitDesign(
            user_id=user.id,
            project_id=payload.project_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            version=1,
            schematic_json=sch,
            pcb_json=pcb,
            erc_drc_json={},
            power_safety_json={},
        )
        rec.erc_drc_json = ElectronicsStudioService.evaluate_schematic_erc(sch)
        db.add(rec)
        db.flush()
        if rec.project_id:
            ElectronicsStudioService._sync_project(db, user, rec)
            ProjectService._record_history(
                db=db,
                project_id=rec.project_id,
                actor_id=user.id,
                event_type="circuit_created",
                module_name="electronics_circuit",
                summary=f"Created schematic & PCB workspace '{rec.name}'.",
                payload={"circuit_id": rec.id},
            )
        db.commit()
        db.refresh(rec)
        return CircuitOut.model_validate(rec)

    @staticmethod
    def update_circuit(
        db: Session,
        user: User,
        circuit_id: str,
        payload: CircuitUpdate,
    ) -> CircuitOut:
        rec = ElectronicsStudioService.get_owned_circuit(db, circuit_id, user)
        if payload.name is not None:
            rec.name = payload.name.strip()
        if payload.description is not None:
            rec.description = payload.description.strip()
        if payload.project_id is not None:
            if payload.project_id:
                ProjectService.get_owned_project(db, payload.project_id, user)
            rec.project_id = payload.project_id or None
        if payload.schematic_json is not None:
            rec.schematic_json = payload.schematic_json
            rec.erc_drc_json = ElectronicsStudioService.evaluate_schematic_erc(payload.schematic_json)
            rec.version += 1
        if payload.pcb_json is not None:
            rec.pcb_json = payload.pcb_json
        if payload.power_safety_json is not None:
            rec.power_safety_json = payload.power_safety_json
        rec.updated_at = utc_now()
        ElectronicsStudioService._sync_project(db, user, rec)
        db.commit()
        db.refresh(rec)
        return CircuitOut.model_validate(rec)

    @staticmethod
    def delete_circuit(db: Session, user: User, circuit_id: str) -> None:
        rec = ElectronicsStudioService.get_owned_circuit(db, circuit_id, user)
        db.delete(rec)
        db.commit()

    @staticmethod
    def evaluate_schematic_erc(schematic: Dict[str, Any]) -> Dict[str, Any]:
        """Deterministic Pin Validation & Electrical Rules Check (ERC)."""
        nodes = {str(n.get("id")): n for n in (schematic.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
        wires = [w for w in (schematic.get("wires") or []) if isinstance(w, dict)]

        errors: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []
        connected_pins: set[tuple[str, str]] = set()
        net_drivers: Dict[str, List[str]] = {}

        for w in wires:
            wid = str(w.get("id") or "")
            fn, fp = str(w.get("from_node") or ""), str(w.get("from_pin") or "")
            tn, tp = str(w.get("to_node") or ""), str(w.get("to_pin") or "")
            net = str(w.get("net_name") or f"NET_{wid}")

            if fn not in nodes or tn not in nodes:
                errors.append({"rule": "DANGLING_WIRE", "wire_id": wid, "message": f"Wire '{net}' references a missing component node."})
                continue

            n_from, n_to = nodes[fn], nodes[tn]
            pin_map_from = {str(p.get("pin") or p.get("name")): p for p in (n_from.get("pins") or [])}
            pin_map_to = {str(p.get("pin") or p.get("name")): p for p in (n_to.get("pins") or [])}

            p_from = pin_map_from.get(fp)
            p_to = pin_map_to.get(tp)
            if p_from is None:
                errors.append({"rule": "UNKNOWN_PIN", "wire_id": wid, "message": f"Unknown pin '{fp}' on {n_from.get('refdes', fn)}."})
            if p_to is None:
                errors.append({"rule": "UNKNOWN_PIN", "wire_id": wid, "message": f"Unknown pin '{tp}' on {n_to.get('refdes', tn)}."})
            if p_from is None or p_to is None:
                continue

            connected_pins.add((fn, fp))
            connected_pins.add((tn, tp))

            t_from = str(p_from.get("type") or "passive")
            t_to = str(p_to.get("type") or "passive")
            v_from = _extract_voltage_num(p_from.get("voltage"))
            v_to = _extract_voltage_num(p_to.get("voltage"))

            # Power-to-ground short check
            is_from_gnd = fp.upper() in ("GND", "VSS") or v_from == 0.0
            is_to_gnd = tp.upper() in ("GND", "VSS") or v_to == 0.0
            is_from_pwr = t_from == "power_out" or (v_from is not None and v_from > 0.5 and "power" in t_from)
            is_to_pwr = t_to == "power_out" or (v_to is not None and v_to > 0.5 and "power" in t_to)
            if (is_from_pwr and is_to_gnd) or (is_to_pwr and is_from_gnd):
                errors.append(
                    {
                        "rule": "POWER_GND_SHORT",
                        "wire_id": wid,
                        "message": f"Direct short between power rail and ground on wire '{net}' ({n_from.get('refdes')}.{fp} -> {n_to.get('refdes')}.{tp}).",
                    }
                )

            # Voltage domain mismatch check (e.g., 5V output into 3.3V input)
            if v_from is not None and v_to is not None and v_from > 0 and v_to > 0:
                if abs(v_from - v_to) > 0.7:
                    errors.append(
                        {
                            "rule": "VOLTAGE_MISMATCH",
                            "wire_id": wid,
                            "message": f"Voltage incompatibility on '{net}': {n_from.get('refdes')}.{fp} ({v_from}V) connected to {n_to.get('refdes')}.{tp} ({v_to}V). Insert a level shifter or regulator.",
                        }
                    )

            # Output-to-output contention check
            if t_from in ("output", "power_out"):
                net_drivers.setdefault(net, []).append(f"{n_from.get('refdes')}.{fp}")
            if t_to in ("output", "power_out"):
                net_drivers.setdefault(net, []).append(f"{n_to.get('refdes')}.{tp}")

        for net, drivers in net_drivers.items():
            if len(set(drivers)) > 1:
                errors.append(
                    {
                        "rule": "OUTPUT_CONTENTION",
                        "message": f"Multiple active drivers on net '{net}': {', '.join(sorted(set(drivers)))}.",
                    }
                )

        # Unconnected power pin check
        for nid, node in nodes.items():
            for pin in node.get("pins") or []:
                pid = str(pin.get("pin") or pin.get("name"))
                if pin.get("type") == "power_in" and (nid, pid) not in connected_pins:
                    warnings.append(
                        {
                            "rule": "UNCONNECTED_POWER_PIN",
                            "message": f"Power input pin '{pid}' on {node.get('refdes', nid)} ({node.get('name')}) is unconnected.",
                        }
                    )

        return {
            "erc_status": "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS"),
            "errors": errors,
            "warnings": warnings,
            "node_count": len(nodes),
            "wire_count": len(wires),
            "result_type": "deterministic_erc_calculation",
            "physically_tested": False,
        }

    @staticmethod
    def run_erc(db: Session, user: User, circuit_id: str) -> CircuitOut:
        rec = ElectronicsStudioService.get_owned_circuit(db, circuit_id, user)
        rec.erc_drc_json = ElectronicsStudioService.evaluate_schematic_erc(rec.schematic_json)
        rec.updated_at = utc_now()
        ElectronicsStudioService._sync_project(db, user, rec)
        db.commit()
        db.refresh(rec)
        return CircuitOut.model_validate(rec)

    @staticmethod
    async def generate_circuit_with_ai(
        db: Session,
        user: User,
        payload: CircuitGenerateRequest,
    ) -> Dict[str, Any]:
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Configure an API key in backend/.env to generate circuits with AI.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        lib = ElectronicsLibraryService.list_components(db)
        comp_brief = "\n".join(
            f"- {c.name} ({c.part_number}, cat={c.category}, pkg={c.package}, fp={c.footprint}, pins={[p.get('pin') for p in c.pins_json]})"
            for c in lib.items[:22]
        )
        proj_ctx = ProjectContextService.build_project_context_block(
            db, user, payload.project_id, payload.prompt
        )
        sys_prompt = (
            "You are BARBARIK AI's Electronics & Circuit Architect (Step 5).\n"
            "Generate a valid schematic JSON + electrical reasoning from the user's circuit description.\n"
            "NEVER invent component ratings or guess unknown pinouts; flag missing components and voltage/current incompatibilities explicitly.\n"
            f"{proj_ctx}\n\n"
            f"REFERENCE LIBRARY:\n{comp_brief}"
        )
        usr_prompt = (
            f"Circuit Request: {payload.prompt}\n"
            f"Supply Voltage Hint: {payload.supply_voltage_v or 'Not specified'}\n\n"
            "Return strictly valid JSON inside ```json ... ``` with keys:\n"
            "- \"name\": short circuit name\n"
            "- \"architecture_summary\": string\n"
            "- \"schematic\": { \"nodes\": [...], \"wires\": [...], \"notes\": string } where each node has id, refdes, name, category, symbol_type, value, package, footprint, x, y, pins ([{pin,name,type,voltage}]), and each wire has id, from_node, from_pin, to_node, to_pin, net_name, signal_type, voltage_v\n"
            "- \"connection_explanations\": array of strings explaining each major connection\n"
            "- \"missing_components\": array of missing supporting parts (decoupling caps, pull-ups, protection, etc.)\n"
            "- \"compatibility_warnings\": array of voltage/current incompatibilities\n"
            "- \"safer_alternatives\": array of safer architecture/component suggestions\n"
        )
        res = await provider.generate(
            AIRequest(
                prompt=usr_prompt,
                system_prompt=sys_prompt,
                temperature=0.25,
                max_tokens=3072,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )
        parsed = _extract_json_dict(res.content)
        sch = parsed.get("schematic")
        if not isinstance(sch, dict) or not isinstance(sch.get("nodes"), list):
            raise ServiceUnavailableError(
                "AI provider did not return valid schematic JSON.",
                code="AI_INVALID_RESPONSE",
                details={"provider": res.provider},
            )

        circuit = ElectronicsStudioService.create_circuit(
            db,
            user,
            CircuitCreate(
                name=str(payload.name or parsed.get("name") or payload.prompt[:60]).strip()[:200],
                description=str(parsed.get("architecture_summary") or payload.prompt),
                project_id=payload.project_id,
                schematic_json=sch,
            ),
        )
        return {
            "circuit": circuit.model_dump(mode="json"),
            "architecture_summary": parsed.get("architecture_summary", ""),
            "connection_explanations": parsed.get("connection_explanations", []),
            "missing_components": parsed.get("missing_components", []),
            "compatibility_warnings": parsed.get("compatibility_warnings", []),
            "safer_alternatives": parsed.get("safer_alternatives", []),
            "provider": res.provider,
            "model": res.model,
        }

    @staticmethod
    async def generate_wiring_diagram(
        db: Session,
        user: User,
        payload: WiringDiagramRequest,
    ) -> Dict[str, Any]:
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Configure an API key in backend/.env to generate AI wiring diagrams.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        proj_ctx = ProjectContextService.build_project_context_block(
            db, user, payload.project_id, f"{payload.board_type} {payload.target_devices}"
        )
        usr_prompt = (
            f"Generate a clear hardware wiring diagram table for:\n"
            f"Controller/Board: {payload.board_type}\n"
            f"Connected Devices/Modules: {payload.target_devices}\n\n"
            "CRITICAL RULE: Never guess pinouts for obscure custom boards when documentation is unavailable—state 'Verify against datasheet' if uncertain.\n"
            "Return strictly valid JSON inside ```json ... ``` with keys:\n"
            "- \"board\": string\n"
            "- \"connections\": array of { \"board_pin\", \"component\", \"component_pin\", \"signal_name\", \"voltage\", \"ground_reference\", \"connection_type\" }\n"
            "- \"power_and_ground_notes\": array of strings\n"
            "- \"warnings\": array of strings\n"
        )
        res = await provider.generate(
            AIRequest(
                prompt=usr_prompt,
                system_prompt=f"You are BARBARIK AI's Hardware Wiring Specialist.\n{proj_ctx}",
                temperature=0.2,
                max_tokens=2048,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )
        parsed = _extract_json_dict(res.content)
        if not isinstance(parsed.get("connections"), list):
            raise ServiceUnavailableError(
                "AI provider did not return valid wiring connections JSON.",
                code="AI_INVALID_RESPONSE",
                details={"provider": res.provider},
            )
        return {**parsed, "provider": res.provider, "model": res.model}
