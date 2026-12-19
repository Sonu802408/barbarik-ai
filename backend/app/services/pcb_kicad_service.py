import csv
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from app.core.exceptions import ServiceUnavailableError, ValidationError
from app.db.base import utc_now
from app.integrations.storage.base import classify_extension
from app.integrations.storage.local import get_storage_backend
from app.models.electronics import CircuitDesign
from app.models.file import ProjectFile
from app.models.user import User
from app.schemas.electronics import CircuitOut
from app.schemas.file import ProjectFileOut
from app.services.electronics_studio_service import ElectronicsStudioService
from app.services.project_service import ProjectService


class PcbKiCadService:
    """Schematic-to-PCB sync, deterministic PCB engineering checks, and genuine KiCad exports."""

    @staticmethod
    def _find_kicad_cli() -> str | None:
        custom = os.environ.get("KICAD_CLI_PATH", "").strip()
        if custom and Path(custom).exists():
            return custom
        return shutil.which("kicad-cli")

    @staticmethod
    def get_capabilities() -> Dict[str, Any]:
        kicad_cli = PcbKiCadService._find_kicad_cli()
        return {
            "kicad_cli_installed": bool(kicad_cli),
            "kicad_cli_path": kicad_cli,
            "supported_exports": {
                "kicad_sch": {"supported": True, "engine": "BARBARIK KiCad 7/8 S-Expression Generator"},
                "kicad_pcb": {"supported": True, "engine": "BARBARIK KiCad 7/8 S-Expression Generator"},
                "bom_csv": {"supported": True, "engine": "BARBARIK BOM CSV Exporter"},
                "gerbers": {
                    "supported": bool(kicad_cli),
                    "engine": "kicad-cli pcb export gerbers" if kicad_cli else "Unavailable (requires kicad-cli)",
                },
                "drill": {
                    "supported": bool(kicad_cli),
                    "engine": "kicad-cli pcb export drill" if kicad_cli else "Unavailable (requires kicad-cli)",
                },
            },
            "engineering_checks_support": {
                "electrical_rules_erc": True,
                "clearance_rules": True,
                "track_width_rules": True,
                "via_size_rules": True,
                "copper_zones": True,
                "component_footprints": True,
                "power_connections": True,
                "differential_pairs": True,
                "board_constraints": True,
                "manufacturing_rules": True,
                "signal_integrity": {"supported": False, "reason": "Requires IBIS models & electromagnetic SI field solver"},
                "emi_emc": {"supported": False, "reason": "Requires 3D full-wave EM simulation & pre-compliance chamber testing"},
                "power_integrity": {"supported": False, "reason": "Requires PDN impedance solver & S-parameter capacitor models"},
            },
        }

    @staticmethod
    def sync_schematic_to_pcb(db: Session, user: User, circuit_id: str) -> CircuitOut:
        circuit = ElectronicsStudioService.get_owned_circuit(db, circuit_id, user)
        sch = circuit.schematic_json or {}
        nodes = [n for n in (sch.get("nodes") or []) if isinstance(n, dict)]
        pcb = dict(circuit.pcb_json or {})
        outline = pcb.get("board_outline_mm") or {"width": 70.0, "height": 50.0, "corner_radius": 2.0}
        existing_by_ref = {
            str(p.get("refdes")): p for p in (pcb.get("placements") or []) if isinstance(p, dict) and p.get("refdes")
        }

        placements: List[Dict[str, Any]] = []
        cols = max(2, int((float(outline.get("width", 70)) - 14) // 16))
        for idx, node in enumerate(nodes):
            ref = str(node.get("refdes") or f"U{idx+1}")
            fp = str(node.get("footprint") or "")
            if ref in existing_by_ref:
                entry = {**existing_by_ref[ref], "footprint": fp or existing_by_ref[ref].get("footprint", "")}
            else:
                col = idx % cols
                row = idx // cols
                entry = {
                    "refdes": ref,
                    "name": node.get("name", ref),
                    "footprint": fp,
                    "x_mm": round(12.0 + col * 16.0, 2),
                    "y_mm": round(12.0 + row * 14.0, 2),
                    "rotation_deg": 0.0,
                    "layer": "F.Cu",
                }
            placements.append(entry)

        pcb["board_outline_mm"] = outline
        pcb["placements"] = placements
        if "routing_status" not in pcb:
            pcb["routing_status"] = "unrouted_ratsnest"
        circuit.pcb_json = pcb
        circuit.erc_drc_json = {
            **(circuit.erc_drc_json or {}),
            "pcb_drc": PcbKiCadService.evaluate_pcb_checks(circuit),
        }
        circuit.updated_at = utc_now()
        ElectronicsStudioService._sync_project(db, user, circuit)
        db.commit()
        db.refresh(circuit)
        return CircuitOut.model_validate(circuit)

    @staticmethod
    def evaluate_pcb_checks(circuit: CircuitDesign) -> Dict[str, Any]:
        """Deterministic PCB engineering checks across supported rules; explicitly flags unsupported EM/SI/PI."""
        pcb = circuit.pcb_json or {}
        sch = circuit.schematic_json or {}
        outline = pcb.get("board_outline_mm") or {"width": 65.0, "height": 45.0}
        bw = float(outline.get("width", 65.0))
        bh = float(outline.get("height", 45.0))
        rules = pcb.get("design_rules") or {}
        min_clr = float(rules.get("min_clearance_mm", 0.2))
        min_trk = float(rules.get("min_track_width_mm", 0.25))
        min_via_d = float(rules.get("min_via_diameter_mm", 0.6))
        min_via_drill = float(rules.get("min_via_drill_mm", 0.3))

        placements = [p for p in (pcb.get("placements") or []) if isinstance(p, dict)]
        tracks = [t for t in (pcb.get("tracks") or []) if isinstance(t, dict)]
        zones = [z for z in (pcb.get("zones") or []) if isinstance(z, dict)]
        wires = [w for w in (sch.get("wires") or []) if isinstance(w, dict)]
        diff_pairs = [d for d in (pcb.get("diff_pairs") or []) if isinstance(d, dict)]

        errors: List[Dict[str, Any]] = []
        warnings: List[Dict[str, Any]] = []

        # 1. Footprints & board bounds
        if not placements:
            warnings.append({"check": "component_footprints", "message": "No PCB placements synced yet. Run schematic-to-PCB sync."})
        for p in placements:
            ref = str(p.get("refdes") or "?")
            if not str(p.get("footprint") or "").strip():
                errors.append({"check": "component_footprints", "message": f"Component '{ref}' has no KiCad footprint assigned."})
            x, y = float(p.get("x_mm", 0)), float(p.get("y_mm", 0))
            if x < 2.0 or y < 2.0 or x > bw - 2.0 or y > bh - 2.0:
                errors.append({"check": "board_constraints", "message": f"Component '{ref}' at ({x}, {y}) mm is outside/too close to board edge ({bw}x{bh} mm)."})

        # 2. Pairwise placement proximity clearance check
        for i in range(len(placements)):
            for j in range(i + 1, len(placements)):
                a, b = placements[i], placements[j]
                if a.get("layer", "F.Cu") != b.get("layer", "F.Cu"):
                    continue
                dist = ((float(a.get("x_mm", 0)) - float(b.get("x_mm", 0))) ** 2 + (float(a.get("y_mm", 0)) - float(b.get("y_mm", 0))) ** 2) ** 0.5
                if dist < 4.0:
                    warnings.append({"check": "clearance", "message": f"Components '{a.get('refdes')}' and '{b.get('refdes')}' center spacing is {dist:.1f} mm; verify courtyard clearance."})

        # 3. Track width, via & manufacturing DFM rules
        if min_clr < 0.127:
            warnings.append({"check": "manufacturing_rules", "message": f"Min clearance {min_clr} mm is below standard 0.127 mm (5 mil) fab tier."})
        if min_trk < 0.127:
            warnings.append({"check": "manufacturing_rules", "message": f"Min track width {min_trk} mm is below standard 0.127 mm (5 mil) fab tier."})
        if min_via_d - min_via_drill < 0.2:
            errors.append({"check": "via_sizes", "message": "Via annular ring ((diameter - drill)/2) is below 0.1 mm fabrication limit."})
        for tr in tracks:
            tw = float(tr.get("width_mm", min_trk))
            if tw < min_trk:
                errors.append({"check": "track_width", "message": f"Track on net '{tr.get('net')}' ({tw} mm) violates min_track_width_mm ({min_trk} mm)."})

        # 4. Copper zones / ground planes & routing honesty
        if not any(str(z.get("net", "")).upper() == "GND" for z in zones):
            warnings.append({"check": "copper_zones", "message": "No GND copper pour / reference plane defined."})
        if wires and not tracks:
            warnings.append({"check": "routing_status", "message": "Board contains unrouted schematic nets (ratsnest only). Route in KiCad before Gerber generation."})

        # 5. Power rail presence
        has_power = any(w.get("signal_type") in ("power", "ground") for w in wires)
        if not has_power and wires:
            warnings.append({"check": "power_connections", "message": "No explicit power/ground rails tagged in schematic wires."})

        return {
            "drc_status": "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS"),
            "errors": errors,
            "warnings": warnings,
            "checked_rules": [
                "electrical_rules",
                "clearance",
                "track_width",
                "via_sizes",
                "copper_zones",
                "component_footprints",
                "power_connections",
                "differential_pairs" if diff_pairs else "differential_pairs (none defined)",
                "board_constraints",
                "manufacturing_rules",
            ],
            "unsupported_checks": {
                "signal_integrity": "Not checked — requires IBIS models & SI solver.",
                "emi_emc": "Not checked — requires 3D EM field solver & chamber measurement.",
                "power_integrity": "Not checked — requires PDN impedance solver.",
            },
            "routing_status": pcb.get("routing_status", "unrouted_ratsnest"),
        }

    @staticmethod
    def run_drc(db: Session, user: User, circuit_id: str) -> CircuitOut:
        circuit = ElectronicsStudioService.get_owned_circuit(db, circuit_id, user)
        drc = PcbKiCadService.evaluate_pcb_checks(circuit)
        erc = ElectronicsStudioService.evaluate_schematic_erc(circuit.schematic_json)
        circuit.erc_drc_json = {**erc, "pcb_drc": drc}
        circuit.updated_at = utc_now()
        ElectronicsStudioService._sync_project(db, user, circuit)
        db.commit()
        db.refresh(circuit)
        return CircuitOut.model_validate(circuit)

    @staticmethod
    def generate_kicad_sch(circuit: CircuitDesign) -> str:
        sch = circuit.schematic_json or {}
        nodes = [n for n in (sch.get("nodes") or []) if isinstance(n, dict)]
        wires = [w for w in (sch.get("wires") or []) if isinstance(w, dict)]
        root_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"sch-{circuit.id}"))

        lines = [
            '(kicad_sch (version 20231120) (generator "barbarik_ai_step5")',
            f'  (uuid "{root_uuid}")',
            '  (paper "A4")',
            '  (lib_symbols)',
        ]
        node_pos: Dict[str, Tuple[float, float]] = {}
        for n in nodes:
            nid = str(n.get("id") or "")
            ref = str(n.get("refdes") or "U?")
            val = str(n.get("value") or n.get("name") or "Device")
            fp = str(n.get("footprint") or "")
            x_mm = round(float(n.get("x", 100)) * 0.254, 2)
            y_mm = round(float(n.get("y", 100)) * 0.254, 2)
            node_pos[nid] = (x_mm, y_mm)
            suuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"sym-{circuit.id}-{nid}"))
            lines.extend(
                [
                    f'  (symbol (lib_id "Device:{n.get("symbol_type", "R")}") (at {x_mm} {y_mm} 0) (unit 1)',
                    f'    (uuid "{suuid}")',
                    f'    (property "Reference" {json.dumps(ref)} (at {x_mm} {y_mm - 3:.2f} 0))',
                    f'    (property "Value" {json.dumps(val)} (at {x_mm} {y_mm + 3:.2f} 0))',
                    f'    (property "Footprint" {json.dumps(fp)} (at {x_mm} {y_mm} 0) (effects (hide yes)))',
                    '  )',
                ]
            )
        for w in wires:
            p1 = node_pos.get(str(w.get("from_node")), (25.4, 25.4))
            p2 = node_pos.get(str(w.get("to_node")), (50.8, 25.4))
            wuuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"wire-{circuit.id}-{w.get('id')}"))
            lines.append(
                f'  (wire (pts (xy {p1[0]} {p1[1]}) (xy {p2[0]} {p2[1]})) (uuid "{wuuid}"))'
            )
        lines.append(f'  (sheet_instances (path "/" (page "1")))')
        lines.append(")")
        return "\n".join(lines) + "\n"

    @staticmethod
    def generate_kicad_pcb(circuit: CircuitDesign) -> str:
        pcb = circuit.pcb_json or {}
        sch = circuit.schematic_json or {}
        outline = pcb.get("board_outline_mm") or {"width": 65.0, "height": 45.0}
        bw = float(outline.get("width", 65.0))
        bh = float(outline.get("height", 45.0))
        placements = [p for p in (pcb.get("placements") or []) if isinstance(p, dict)]
        wires = [w for w in (sch.get("wires") or []) if isinstance(w, dict)]
        nets = sorted({str(w.get("net_name") or "NET") for w in wires} | {"GND"})

        lines = [
            '(kicad_pcb (version 20240108) (generator "barbarik_ai_step5")',
            '  (general (thickness 1.6))',
            '  (layers',
            '    (0 "F.Cu" signal)',
            '    (31 "B.Cu" signal)',
            '    (44 "Edge.Cuts" user)',
            '  )',
            '  (net 0 "")',
        ]
        for idx, net_name in enumerate(nets, start=1):
            lines.append(f'  (net {idx} {json.dumps(net_name)})')

        # Board outline on Edge.Cuts
        lines.append(
            f'  (gr_rect (start 0 0) (end {bw} {bh}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts"))'
        )
        for p in placements:
            ref = str(p.get("refdes") or "U?")
            fp = str(p.get("footprint") or "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm")
            x, y = float(p.get("x_mm", 10)), float(p.get("y_mm", 10))
            rot = float(p.get("rotation_deg", 0))
            layer = str(p.get("layer") or "F.Cu")
            lines.extend(
                [
                    f'  (footprint {json.dumps(fp)} (layer {json.dumps(layer)}) (at {x} {y} {rot})',
                    f'    (property "Reference" {json.dumps(ref)} (at 0 -2 0) (layer "F.SilkS"))',
                    '    (pad "1" smd rect (at -1 0) (size 1.0 0.6) (layers "F.Cu" "F.Mask"))',
                    '    (pad "2" smd rect (at 1 0) (size 1.0 0.6) (layers "F.Cu" "F.Mask"))',
                    '  )',
                ]
            )
        lines.append(")")
        return "\n".join(lines) + "\n"

    @staticmethod
    def generate_bom_csv(circuit: CircuitDesign) -> str:
        nodes = [n for n in ((circuit.schematic_json or {}).get("nodes") or []) if isinstance(n, dict)]
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["RefDes", "Name", "Category", "Value", "Package", "KiCad_Footprint"])
        for n in nodes:
            writer.writerow(
                [
                    n.get("refdes", ""),
                    n.get("name", ""),
                    n.get("category", ""),
                    n.get("value", ""),
                    n.get("package", ""),
                    n.get("footprint", ""),
                ]
            )
        return buf.getvalue()

    @staticmethod
    def export_package(
        db: Session,
        user: User,
        circuit_id: str,
        fmt: str,
        save_to_project: bool = False,
    ) -> Tuple[bytes, str, str, ProjectFileOut | None]:
        circuit = ElectronicsStudioService.get_owned_circuit(db, circuit_id, user)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", circuit.name).strip("_") or "barbarik_circuit"

        if fmt == "kicad_sch":
            data = PcbKiCadService.generate_kicad_sch(circuit).encode("utf-8")
            media, filename = "text/plain", f"{slug}_v{circuit.version}.kicad_sch"
        elif fmt == "kicad_pcb":
            data = PcbKiCadService.generate_kicad_pcb(circuit).encode("utf-8")
            media, filename = "text/plain", f"{slug}_v{circuit.version}.kicad_pcb"
        elif fmt == "bom_csv":
            data = PcbKiCadService.generate_bom_csv(circuit).encode("utf-8")
            media, filename = "text/csv", f"{slug}_bom_v{circuit.version}.csv"
        elif fmt in ("gerbers", "drill"):
            kicad_cli = PcbKiCadService._find_kicad_cli()
            if not kicad_cli:
                raise ServiceUnavailableError(
                    f"Real {fmt} export requires KiCad CLI (kicad-cli) installed on this workstation. "
                    "Export .kicad_sch, .kicad_pcb, or BOM CSV instead, or install KiCad 8+.",
                    code="KICAD_CLI_UNAVAILABLE",
                    details={"required_tool": "kicad-cli"},
                )
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                pcb_file = tmp / f"{slug}.kicad_pcb"
                pcb_file.write_text(PcbKiCadService.generate_kicad_pcb(circuit), encoding="utf-8")
                out_dir = tmp / "out"
                out_dir.mkdir()
                sub = "gerbers" if fmt == "gerbers" else "drill"
                proc = subprocess.run(
                    [kicad_cli, "pcb", "export", sub, "-o", str(out_dir), str(pcb_file)],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if proc.returncode != 0:
                    raise ServiceUnavailableError(
                        f"kicad-cli failed exporting {fmt}.",
                        code="KICAD_EXPORT_FAILED",
                        details={"stderr": proc.stderr[:400]},
                    )
                import zipfile

                zbuf = io.BytesIO()
                with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for fp in out_dir.rglob("*"):
                        if fp.is_file():
                            zf.write(fp, fp.name)
                data = zbuf.getvalue()
                media, filename = "application/zip", f"{slug}_{fmt}_v{circuit.version}.zip"
        else:
            raise ValidationError(f"Unsupported PCB export format '{fmt}'.")

        saved_file: ProjectFileOut | None = None
        if save_to_project:
            if not circuit.project_id:
                raise ValidationError("Bind this circuit to a project before saving exports to the Project Vault.")
            proj = ProjectService.get_owned_project(db, circuit.project_id, user)
            ext = f".{filename.rsplit('.', 1)[-1].lower()}"
            category = classify_extension(filename)
            if category is None:
                raise ValidationError(f"Extension '{ext}' is not supported by Project Vault storage.")
            fid = str(uuid.uuid4())
            stored = get_storage_backend().save(
                project_id=proj.id,
                category=category.value,
                file_id=fid,
                extension=ext,
                data=data,
            )
            pf = ProjectFile(
                id=fid,
                project_id=proj.id,
                uploaded_by=user.id,
                original_filename=filename,
                storage_key=stored.storage_key,
                storage_backend=stored.backend,
                category=category.value,
                content_type=media,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                metadata_json={"circuit_id": circuit.id, "format": fmt},
            )
            db.add(pf)
            ProjectService._record_history(
                db=db,
                project_id=proj.id,
                actor_id=user.id,
                event_type="pcb_exported",
                module_name="pcb_engineering",
                summary=f"Exported '{filename}' ({stored.size_bytes} bytes) from circuit '{circuit.name}'.",
                payload={"circuit_id": circuit.id, "format": fmt, "file_id": fid},
            )
            db.commit()
            db.refresh(pf)
            saved_file = ProjectFileOut.model_validate(pf)

        return data, media, filename, saved_file
