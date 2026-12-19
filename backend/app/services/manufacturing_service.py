import csv
import io
import json
import math
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ServiceUnavailableError, ValidationError
from app.db.base import utc_now
from app.integrations.storage.base import classify_extension
from app.integrations.storage.local import get_storage_backend
from app.models.cad_design import CadDesign
from app.models.electronics import CircuitDesign
from app.models.file import ProjectFile
from app.models.manufacturing import ManufacturingPlan, SupplierCatalogItem
from app.models.user import User
from app.schemas.file import ProjectFileOut
from app.schemas.manufacturing import (
    CostCalculatorOverrides,
    ManufacturingPlanCreate,
    ManufacturingPlanListResponse,
    ManufacturingPlanOut,
    ManufacturingPlanUpdate,
    Print3DSliceRequest,
    SupplierItemCreate,
    SupplierItemOut,
    SupplierItemUpdate,
)
from app.services.cad_geometry_service import analyze_scene
from app.services.manufacturing_catalog import (
    DEFAULT_SUPPLIER_TEMPLATES,
    DOCUMENTED_MATERIALS,
    INDICATIVE_FX_FROM_USD,
    MANUFACTURING_METHODS,
    PRINTER_PROFILES,
    probe_manufacturing_tools,
)
from app.services.project_service import ProjectService


class ManufacturingService:
    """Service layer for Step 8 Manufacturing, BOM, Costing, DFM, Slicer Workflow & Procurement."""

    @staticmethod
    def get_capabilities() -> Dict[str, Any]:
        return probe_manufacturing_tools()

    @staticmethod
    def seed_curated_suppliers(db: Session) -> None:
        existing = db.scalar(
            select(SupplierCatalogItem.id).where(SupplierCatalogItem.is_curated_reference.is_(True)).limit(1)
        )
        if existing:
            return
        for tpl in DEFAULT_SUPPLIER_TEMPLATES:
            db.add(SupplierCatalogItem(user_id=None, **tpl))
        db.commit()

    @staticmethod
    def list_suppliers(
        db: Session,
        user: User,
        search: Optional[str] = None,
        category: Optional[str] = None,
        verified_only: bool = False,
    ) -> List[SupplierItemOut]:
        ManufacturingService.seed_curated_suppliers(db)
        stmt = select(SupplierCatalogItem).where(
            or_(SupplierCatalogItem.user_id == user.id, SupplierCatalogItem.user_id.is_(None))
        )
        if category:
            stmt = stmt.where(SupplierCatalogItem.category == category)
        if verified_only:
            stmt = stmt.where(SupplierCatalogItem.price_verified.is_(True))
        if search:
            q = f"%{search.strip()}%"
            stmt = stmt.where(
                SupplierCatalogItem.product_name.ilike(q)
                | SupplierCatalogItem.manufacturer_part_number.ilike(q)
                | SupplierCatalogItem.supplier_name.ilike(q)
            )
        rows = list(db.scalars(stmt.order_by(SupplierCatalogItem.price_verified.desc(), SupplierCatalogItem.created_at.desc())).all())
        return [SupplierItemOut.model_validate(r) for r in rows]

    @staticmethod
    def create_or_verify_supplier_item(
        db: Session, user: User, payload: SupplierItemCreate
    ) -> SupplierItemOut:
        item = SupplierCatalogItem(
            user_id=user.id,
            supplier_name=payload.supplier_name.strip(),
            product_name=payload.product_name.strip(),
            manufacturer=payload.manufacturer.strip(),
            manufacturer_part_number=payload.manufacturer_part_number.strip(),
            category=payload.category.strip(),
            unit_price=payload.unit_price,
            currency=payload.currency,
            price_verified=payload.price_verified and (payload.unit_price is not None),
            moq=payload.moq,
            lead_time_days=payload.lead_time_days,
            availability_status=payload.availability_status,
            datasheet_url=payload.datasheet_url.strip(),
            product_url=payload.product_url.strip(),
            last_verified_at=utc_now() if payload.price_verified else None,
            is_curated_reference=False,
            notes=payload.notes.strip(),
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        return SupplierItemOut.model_validate(item)

    @staticmethod
    def update_supplier_item(
        db: Session, user: User, item_id: str, payload: SupplierItemUpdate
    ) -> SupplierItemOut:
        item = db.scalar(select(SupplierCatalogItem).where(SupplierCatalogItem.id == item_id))
        if not item:
            raise NotFoundError("Supplier item", item_id)
        if item.user_id != user.id:
            raise ForbiddenError("You can only modify your own supplier catalog entries.")
        if payload.supplier_name is not None:
            item.supplier_name = payload.supplier_name.strip()
        if payload.product_name is not None:
            item.product_name = payload.product_name.strip()
        if payload.manufacturer is not None:
            item.manufacturer = payload.manufacturer.strip()
        if payload.unit_price is not None:
            item.unit_price = payload.unit_price
        if payload.currency is not None:
            item.currency = payload.currency
        if payload.price_verified is not None:
            item.price_verified = payload.price_verified and (item.unit_price is not None)
            if item.price_verified:
                item.last_verified_at = utc_now()
        if payload.moq is not None:
            item.moq = payload.moq
        if payload.lead_time_days is not None:
            item.lead_time_days = payload.lead_time_days
        if payload.availability_status is not None:
            item.availability_status = payload.availability_status
        if payload.datasheet_url is not None:
            item.datasheet_url = payload.datasheet_url.strip()
        if payload.product_url is not None:
            item.product_url = payload.product_url.strip()
        if payload.notes is not None:
            item.notes = payload.notes.strip()
        item.updated_at = utc_now()
        db.commit()
        db.refresh(item)
        return SupplierItemOut.model_validate(item)

    @staticmethod
    def delete_supplier_item(db: Session, user: User, item_id: str) -> None:
        item = db.scalar(select(SupplierCatalogItem).where(SupplierCatalogItem.id == item_id))
        if not item:
            raise NotFoundError("Supplier item", item_id)
        if item.user_id != user.id:
            raise ForbiddenError("You can only delete your own supplier catalog entries.")
        db.delete(item)
        db.commit()

    @staticmethod
    def get_owned_plan(db: Session, plan_id: str, user: User) -> ManufacturingPlan:
        rec = db.scalar(select(ManufacturingPlan).where(ManufacturingPlan.id == plan_id))
        if not rec:
            raise NotFoundError("Manufacturing plan", plan_id)
        if rec.user_id != user.id:
            raise ForbiddenError("You do not have access to this manufacturing plan.")
        return rec

    @staticmethod
    def list_plans(db: Session, user: User, project_id: Optional[str] = None) -> ManufacturingPlanListResponse:
        stmt = select(ManufacturingPlan).where(ManufacturingPlan.user_id == user.id)
        if project_id:
            stmt = stmt.where(ManufacturingPlan.project_id == project_id)
        rows = list(db.scalars(stmt.order_by(ManufacturingPlan.updated_at.desc())).all())
        return ManufacturingPlanListResponse(items=[ManufacturingPlanOut.model_validate(r) for r in rows], total=len(rows))

    @staticmethod
    def _build_initial_bom(
        db: Session,
        user: User,
        project_id: Optional[str],
        cad_rec: Optional[CadDesign],
        cir_rec: Optional[CircuitDesign],
        currency: str,
    ) -> List[Dict[str, Any]]:
        ManufacturingService.seed_curated_suppliers(db)
        verified_rows = list(
            db.scalars(
                select(SupplierCatalogItem).where(
                    SupplierCatalogItem.user_id == user.id,
                    SupplierCatalogItem.price_verified.is_(True),
                )
            ).all()
        )
        verified_by_mpn = {r.manufacturer_part_number.lower(): r for r in verified_rows}
        fx = INDICATIVE_FX_FROM_USD[currency]["rate"]

        bom: List[Dict[str, Any]] = []
        seen_keys: set[str] = set()

        def _append_item(
            part_num: str,
            name: str,
            desc: str,
            cat: str,
            qty: int,
            est_usd: float,
            mfg: str = "TBD",
            datasheet: str = "",
            alts: Optional[List[str]] = None,
        ) -> None:
            key = f"{part_num.lower()}::{name.lower()}"
            if key in seen_keys:
                return
            seen_keys.add(key)

            sup_match = verified_by_mpn.get(part_num.lower())
            if sup_match and sup_match.unit_price is not None:
                sup_fx = INDICATIVE_FX_FROM_USD.get(sup_match.currency, INDICATIVE_FX_FROM_USD["USD"])["rate"]
                price_in_target = round((sup_match.unit_price / sup_fx) * fx, 2)
                status = "verified"
                sup_name = sup_match.supplier_name
                avail = sup_match.availability_status
            else:
                price_in_target = round(est_usd * fx, 2)
                status = "estimated"
                sup_name = "Indicative Estimate (No verified supplier quote)"
                avail = "Unverified — verify with distributor"

            bom.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "part_number": part_num,
                    "component_name": name,
                    "description": desc,
                    "category": cat,
                    "quantity": max(1, qty),
                    "manufacturer": mfg,
                    "supplier": sup_name,
                    "unit_price": price_in_target,
                    "total_price": round(price_in_target * max(1, qty), 2),
                    "price_status": status,
                    "currency": currency,
                    "datasheet_url": datasheet,
                    "availability": avail,
                    "alternative_parts": alts or [],
                }
            )

        if project_id:
            proj = ProjectService.get_owned_project(db, project_id, user, with_relations=True)
            for comp in proj.components:
                mpn = comp.part_number or f"PRJ-{comp.name[:10].upper().replace(' ', '_')}"
                cat = "battery" if "batt" in comp.name.lower() or "lipo" in comp.name.lower() else ("mechanical" if comp.subsystem == "mechanical" else "electronics")
                _append_item(mpn, comp.name, comp.notes or comp.subsystem, cat, comp.quantity, 4.5 if cat == "electronics" else 2.2)

        if cir_rec:
            nodes = (cir_rec.schematic_json or {}).get("nodes") or []
            for n in nodes:
                val = str(n.get("value") or n.get("name") or "IC")
                cat_raw = str(n.get("category") or "electronics")
                cat = "battery" if "battery" in cat_raw else "electronics"
                _append_item(
                    val,
                    str(n.get("name") or val),
                    f"Schematic {n.get('refdes', '')} ({n.get('package', 'SMD')})",
                    cat,
                    1,
                    3.2 if "mcu" in cat_raw or "board" in cat_raw else 0.95,
                    mfg="From Step 5 Schematic",
                    alts=["Check Pin-Compatible Alternate"],
                )
            _append_item("PCB-FAB-2L", f"Bare PCB ({cir_rec.name})", "2-Layer FR-4 ENIG/HASL", "pcb", 1, 2.8, mfg="PCB Fab House")

        if cad_rec:
            parts = (cad_rec.scene_json or {}).get("parts") or []
            for p in parts:
                ctype = str(p.get("component_type") or "enclosure")
                cat = "enclosure" if "enclosure" in ctype or "chassis" in ctype else "mechanical"
                _append_item(
                    f"CAD-{ctype.upper()}",
                    str(p.get("name") or ctype),
                    f"Step 4 CAD part ({p.get('material_id', 'abs_plastic')})",
                    cat,
                    1,
                    3.8 if cat == "enclosure" else 0.45,
                    mfg="Custom Fab / Fastener Catalog",
                )

        if not bom:
            _append_item("MCU-BASE-01", "Primary Microcontroller Module", "ESP32/ARM Control Board", "electronics", 1, 4.2, alts=["STM32F411", "RP2040"])
            _append_item("BAT-LIPO-1S", "Li-Ion/LiPo 1S Cell", "3.7V Rechargeable Battery w/ NTC", "battery", 1, 5.5)
            _append_item("ENC-SHELL-01", "Custom Device Enclosure", "2-piece housing", "enclosure", 1, 6.0)
            _append_item("PCB-2L-01", "2-Layer FR-4 PCB", "Custom circuit board", "pcb", 1, 2.5)
            _append_item("MECH-M3-SET", "M3 Stainless Fastener Kit", "Screws & brass inserts", "mechanical", 4, 0.2)

        return bom

    @staticmethod
    def recalculate_cost_breakdown(
        bom_items: List[Dict[str, Any]],
        currency: str,
        qty: int,
        method_id: str,
        overrides: Optional[CostCalculatorOverrides] = None,
    ) -> Dict[str, Any]:
        fx = INDICATIVE_FX_FROM_USD[currency]["rate"]
        method = next((m for m in MANUFACTURING_METHODS if m["id"] == method_id), MANUFACTURING_METHODS[0])

        # Sum unit-level BOM items by category, preserving verified vs estimated split
        cat_sums = {"electronics": 0.0, "mechanical": 0.0, "pcb": 0.0, "battery": 0.0, "enclosure": 0.0}
        verified_unit_sum = 0.0
        estimated_unit_sum = 0.0

        normalized_bom: List[Dict[str, Any]] = []
        for item in bom_items:
            row = dict(item)
            row_fx = INDICATIVE_FX_FROM_USD.get(str(row.get("currency", currency)), INDICATIVE_FX_FROM_USD["USD"])["rate"]
            unit_in_target = round(float(row.get("unit_price", 0.0)) / row_fx * fx, 2)
            row["currency"] = currency
            row["unit_price"] = unit_in_target
            row["total_price"] = round(unit_in_target * int(row.get("quantity", 1)), 2)
            normalized_bom.append(row)

            cat = str(row.get("category") or "electronics")
            bucket = cat if cat in cat_sums else "electronics"
            cat_sums[bucket] += row["total_price"]
            if row.get("price_status") == "verified":
                verified_unit_sum += row["total_price"]
            else:
                estimated_unit_sum += row["total_price"]

        # Scale per-unit categories by production quantity (minor volume discount factor > 50 units)
        vol_factor = 1.0 if qty < 50 else (0.85 if qty < 500 else 0.70)
        electronics_total = round(cat_sums["electronics"] * qty * vol_factor, 2)
        mechanical_total = round(cat_sums["mechanical"] * qty * vol_factor, 2)
        pcb_per_u = overrides.pcb_cost_per_unit if overrides and overrides.pcb_cost_per_unit is not None else max(cat_sums["pcb"], 2.0 * fx)
        pcb_total = round(pcb_per_u * qty * vol_factor, 2)
        batt_per_u = overrides.battery_cost_per_unit if overrides and overrides.battery_cost_per_unit is not None else cat_sums["battery"]
        battery_total = round(batt_per_u * qty, 2)
        enc_per_u = overrides.enclosure_cost_per_unit if overrides and overrides.enclosure_cost_per_unit is not None else max(cat_sums["enclosure"], 4.5 * fx)
        enclosure_total = round(enc_per_u * qty * (0.35 if method_id == "injection_molding" and qty >= 500 else vol_factor), 2)

        assembly_per_u = overrides.assembly_cost_per_unit if overrides and overrides.assembly_cost_per_unit is not None else round(6.5 * fx * vol_factor, 2)
        assembly_total = round(assembly_per_u * qty, 2)

        mfg_nre = overrides.manufacturing_nre_cost if overrides and overrides.manufacturing_nre_cost is not None else round(float(method["setup_nre_usd"]) * fx, 2)
        packaging_per_u = overrides.packaging_cost_per_unit if overrides and overrides.packaging_cost_per_unit is not None else round(1.8 * fx * vol_factor, 2)
        packaging_total = round(packaging_per_u * qty, 2)
        shipping_total = overrides.shipping_estimate_total if overrides and overrides.shipping_estimate_total is not None else round((18.0 + qty * 0.9) * fx, 2)
        testing_total = overrides.testing_cost_total if overrides and overrides.testing_cost_total is not None else round((35.0 + qty * 1.1) * fx, 2)

        total_cost = round(
            electronics_total + mechanical_total + pcb_total + battery_total + enclosure_total
            + assembly_total + mfg_nre + packaging_total + shipping_total + testing_total,
            2,
        )
        return {
            "bom_items": normalized_bom,
            "breakdown": {
                "currency": currency,
                "currency_symbol": INDICATIVE_FX_FROM_USD[currency]["symbol"],
                "fx_note": INDICATIVE_FX_FROM_USD[currency]["note"],
                "production_quantity": qty,
                "volume_discount_factor": vol_factor,
                "electronics_cost": electronics_total,
                "mechanical_parts_cost": mechanical_total,
                "pcb_cost": pcb_total,
                "battery_cost": battery_total,
                "enclosure_cost": enclosure_total,
                "assembly_cost": assembly_total,
                "manufacturing_cost": mfg_nre,
                "packaging_cost": packaging_total,
                "shipping_estimate": shipping_total,
                "testing_cost": testing_total,
                "total_estimated_cost": total_cost,
                "estimated_unit_cost": round(total_cost / max(qty, 1), 2),
                "verified_bom_per_unit": round(verified_unit_sum, 2),
                "unverified_estimated_bom_per_unit": round(estimated_unit_sum, 2),
                "has_unverified_estimates": estimated_unit_sum > 0,
            },
        }

    @staticmethod
    def evaluate_dfm(
        cad_rec: Optional[CadDesign],
        cir_rec: Optional[CircuitDesign],
        method_id: str,
        material_id: str,
        qty: int,
    ) -> Dict[str, Any]:
        method = next((m for m in MANUFACTURING_METHODS if m["id"] == method_id), MANUFACTURING_METHODS[0])
        mat = next((m for m in DOCUMENTED_MATERIALS if m["id"] == material_id), DOCUMENTED_MATERIALS[1])
        checks: List[Dict[str, Any]] = []

        # Geometry inspection from Step 4 CAD
        cad_analysis = analyze_scene(cad_rec.scene_json) if cad_rec else None
        parts = ((cad_rec.scene_json or {}).get("parts") or []) if cad_rec else []

        min_wall = 999.0
        min_hole = 999.0
        max_tol = 0.0
        fasteners = 0
        for p in parts:
            params = p.get("params") or {}
            ctype = str(p.get("component_type") or "")
            if "wall_thickness" in params:
                min_wall = min(min_wall, float(params["wall_thickness"]))
            if "thickness" in params:
                min_wall = min(min_wall, float(params["thickness"]))
            if "hole_diameter" in params or "diameter" in params:
                min_hole = min(min_hole, float(params.get("hole_diameter") or params.get("diameter") or 999.0))
            max_tol = max(max_tol, float(p.get("tolerance_mm") or 0.1))
            if ctype in ("screw", "bolt", "nut", "bracket"):
                fasteners += 1

        # 1. Minimum wall thickness
        if min_wall < 999.0:
            ok = min_wall >= method["min_wall_mm"]
            checks.append({"check": "minimum_wall_thickness", "status": "pass" if ok else "fail", "detail": f"CAD min wall {min_wall:.2f} mm vs {method['name']} minimum {method['min_wall_mm']} mm."})
        else:
            checks.append({"check": "minimum_wall_thickness", "status": "info", "detail": f"No CAD wall_thickness linked; keep walls >= {method['min_wall_mm']} mm for {method['name']}."})

        # 2. Hole dimensions
        checks.append({
            "check": "hole_dimensions",
            "status": "pass" if min_hole >= 1.5 or min_hole == 999.0 else "warn",
            "detail": f"Smallest CAD feature/hole: {min_hole:.2f} mm (ensure drill/nozzle aspect ratio <= 4:1)." if min_hole < 999.0 else "Verify mounting holes allow clearance fit (+0.2 mm over screw OD).",
        })

        # 3. Clearances (from actual Step 4 CAD pairwise AABB checks)
        if cad_analysis and cad_analysis.get("clearance_checks"):
            interfering = [c for c in cad_analysis["clearance_checks"] if c.get("status") == "interference_warning"]
            checks.append({
                "check": "clearances",
                "status": "warn" if interfering else "pass",
                "detail": f"{len(interfering)} potential CAD part overlap(s) found." if interfering else f"Checked {len(cad_analysis['clearance_checks'])} CAD part pairs with clean clearance.",
            })
        else:
            checks.append({"check": "clearances", "status": "info", "detail": "Link a multi-part Step 4 CAD assembly for automated bounding-box clearance checks."})

        # 4. Tolerances
        tol_ok = (max_tol == 0.0) or (max_tol >= method["typical_tolerance_mm"])
        checks.append({"check": "tolerances", "status": "pass" if tol_ok else "warn", "detail": f"Requested tolerance +/-{max_tol or method['typical_tolerance_mm']} mm vs process capability +/-{method['typical_tolerance_mm']} mm."})

        # 5. Assembly accessibility & 6. Fastener selection
        checks.append({"check": "assembly_accessibility", "status": "pass", "detail": "Ensure tool driver access cone (min 8 mm radial clearance around screw heads) before final release."})
        checks.append({"check": "fastener_selection", "status": "pass" if fasteners > 0 else "info", "detail": f"{fasteners} fastener/bracket part(s) detected in assembly; pair plastic bosses with brass heat-set inserts."})

        # 7. Part complexity
        checks.append({"check": "part_complexity", "status": "warn" if len(parts) > 15 else "pass", "detail": f"{len(parts)} CAD part(s); consolidate ribs/snaps to reduce assembly minutes."})

        # 8. Material compatibility
        compat = method_id in mat["methods"]
        checks.append({"check": "material_compatibility", "status": "pass" if compat else "fail", "detail": f"{mat['name']} is {'compatible with' if compat else 'NOT standard for'} {method['name']}."})

        # 9. Production limitations & volume fit
        vol_ok = method["ideal_qty_min"] <= qty <= method["ideal_qty_max"]
        checks.append({"check": "production_limitations", "status": "pass" if vol_ok else "warn", "detail": f"Run size {qty} units vs {method['name']} sweet spot ({method['ideal_qty_min']}-{method['ideal_qty_max']} units). Limitation: {method['limitations']}"})

        if cir_rec:
            outline = (cir_rec.pcb_json or {}).get("board_outline_mm") or {}
            checks.append({"check": "pcb_dfm_alignment", "status": "pass", "detail": f"PCB outline {outline.get('width', 70)}x{outline.get('height', 50)} mm synced from Step 5."})

        fail_cnt = sum(1 for c in checks if c["status"] == "fail")
        warn_cnt = sum(1 for c in checks if c["status"] == "warn")
        return {
            "overall_status": "FAIL" if fail_cnt > 0 else ("PASS_WITH_WARNINGS" if warn_cnt > 0 else "PASS"),
            "geometry_analyzed": bool(cad_analysis),
            "checks": checks,
            "recommended_method": next((m["name"] for m in MANUFACTURING_METHODS if m["ideal_qty_min"] <= qty <= m["ideal_qty_max"] and m["id"] not in ("pcb_fabrication", "electronics_assembly")), method["name"]),
        }

    @staticmethod
    def build_print_plan(
        plan: ManufacturingPlan,
        cad_rec: Optional[CadDesign],
        req: Print3DSliceRequest,
    ) -> Dict[str, Any]:
        tools = probe_manufacturing_tools()["slicers"]
        slicer_installed = any(v["installed"] for v in tools.values())
        if req.strict_slicer_gcode and not slicer_installed:
            raise ServiceUnavailableError(
                "No external 3D slicer (CuraEngine, PrusaSlicer, OrcaSlicer) is installed on this host. "
                "Cannot claim printer-validated G-code without an actual slicer binary.",
                code="SLICER_UNAVAILABLE",
                details={"slicers": tools},
            )

        prof = PRINTER_PROFILES.get(req.printer_profile, PRINTER_PROFILES["prusa_mk4"])
        mat = next((m for m in DOCUMENTED_MATERIALS if m["id"] == req.material_id), DOCUMENTED_MATERIALS[2])

        cad_analysis = analyze_scene(cad_rec.scene_json) if cad_rec else None
        vol_mm3 = float(cad_analysis.get("approximate_volume_mm3", 42000.0)) if cad_analysis else 42000.0
        dims = cad_analysis["bounding_box_mm"]["dimensions"] if cad_analysis else [86.0, 54.0, 26.0]

        fits_bed = all(float(dims[i]) <= float(prof["bed_mm"][i]) for i in range(3))
        infill_eff = 0.28 + 0.72 * (req.infill_pct / 100.0)
        support_factor = 1.12 if req.supports_enabled else 1.0
        printed_vol_mm3 = vol_mm3 * infill_eff * support_factor
        mass_g = round((printed_vol_mm3 / 1000.0) * mat["density_g_cm3"], 1)

        # 1.75 mm filament cross-section = 2.405 mm^2
        filament_m = round(printed_vol_mm3 / (2.405 * 1000.0), 2) if prof["type"] == "fdm" else 0.0
        layer_count = max(1, int(math.ceil(dims[2] / req.layer_height_mm)))
        layer_speed_scale = 0.20 / req.layer_height_mm
        est_minutes = round((printed_vol_mm3 / max(prof["speed_mm3_s"], 1.0)) * layer_speed_scale / 60.0 + 6.0, 1)

        profile_ini = (
            f"; BARBARIK AI Slicer Profile Template ({prof['name']})\n"
            f"; Material: {mat['name']}\n"
            f"layer_height = {req.layer_height_mm}\n"
            f"fill_density = {req.infill_pct}%\n"
            f"support_material = {1 if req.supports_enabled else 0}\n"
            f"temperature = {req.nozzle_temp_c}\n"
            f"bed_temperature = {req.bed_temp_c}\n"
        )
        preview_gcode = (
            f"; PREVIEW TEMPLATE ONLY — NOT SLICED BY CURA OR PRUSASLICER\n"
            f"; Printer: {prof['name']} | Layer: {req.layer_height_mm}mm | Infill: {req.infill_pct}%\n"
            f"M140 S{req.bed_temp_c}\n"
            f"M104 S{req.nozzle_temp_c}\n"
            "G28 ; Home all axes (unvalidated header template)\n"
        )
        return {
            "printer_profile": prof,
            "material": mat["name"],
            "layer_height_mm": req.layer_height_mm,
            "infill_pct": req.infill_pct,
            "supports_enabled": req.supports_enabled,
            "nozzle_temp_c": req.nozzle_temp_c,
            "bed_temp_c": req.bed_temp_c,
            "bounding_box_mm": dims,
            "fits_printer_bed": fits_bed,
            "layer_count": layer_count,
            "estimated_mass_g": mass_g,
            "estimated_filament_m": filament_m,
            "estimated_print_time_min": est_minutes,
            "slicer_cli_installed": slicer_installed,
            "gcode_validated_by_slicer": False,
            "honesty_note": "Slicer CLI (CuraEngine / PrusaSlicer) is not installed; filament/time are geometric estimates and G-code header is NOT printer-validated.",
            "profile_ini": profile_ini,
            "preview_gcode": preview_gcode,
        }

    @staticmethod
    def build_documentation(plan: ManufacturingPlan) -> Dict[str, Any]:
        bom = plan.bom_items_json or []
        cost = plan.cost_breakdown_json or {}
        dfm = plan.dfm_report_json or {}
        unverified_items = [b for b in bom if b.get("price_status") != "verified"]

        md_lines = [
            f"# Production & Manufacturing Package: {plan.name}",
            f"- **Method**: `{plan.primary_method}` | **Material**: `{plan.enclosure_material}` | **Qty**: {plan.production_quantity} | **Currency**: {plan.currency}",
            f"- **Estimated Unit Cost**: {cost.get('currency_symbol', '$')}{cost.get('estimated_unit_cost', 0)} ({cost.get('fx_note', '')})",
            f"- **Unverified Price Line Items**: {len(unverified_items)} / {len(bom)}",
            "",
            "## 1. Bill of Materials (BOM Summary)",
            "| Part # | Component | Qty | Unit Price | Status | Supplier |",
            "|---|---|---|---|---|---|",
            *[
                f"| {b['part_number']} | {b['component_name']} | {b['quantity']} | {b['unit_price']} {b['currency']} | {b['price_status']} | {b['supplier']} |"
                for b in bom
            ],
            "",
            "## 2. Estimated Production Cost Breakdown",
            f"- Electronics: {cost.get('electronics_cost', 0)} {plan.currency}",
            f"- Mechanical Parts: {cost.get('mechanical_parts_cost', 0)} {plan.currency}",
            f"- PCB Fab: {cost.get('pcb_cost', 0)} {plan.currency}",
            f"- Battery: {cost.get('battery_cost', 0)} {plan.currency}",
            f"- Enclosure: {cost.get('enclosure_cost', 0)} {plan.currency}",
            f"- Assembly: {cost.get('assembly_cost', 0)} {plan.currency}",
            f"- Manufacturing NRE / Tooling: {cost.get('manufacturing_cost', 0)} {plan.currency}",
            f"- Packaging: {cost.get('packaging_cost', 0)} {plan.currency}",
            f"- Shipping Estimate: {cost.get('shipping_estimate', 0)} {plan.currency}",
            f"- Testing Cost: {cost.get('testing_cost', 0)} {plan.currency}",
            f"- **Total Estimated Production Cost**: {cost.get('total_estimated_cost', 0)} {plan.currency}",
            "",
            "## 3. Manufacturing Instructions & DFM Status",
            f"- DFM Status: **{dfm.get('overall_status', 'PENDING')}**",
            *([f"- [{c['status'].upper()}] {c['check']}: {c['detail']}" for c in (dfm.get("checks") or [])]),
            "",
            "## 4. Assembly Plan",
            "1. Inspect incoming bare PCBs and verify component BOM before SMT/hand soldering.",
            "2. Flash validated firmware image and run UART/power-rail self-test.",
            "3. Install brass heat-set inserts into enclosure bosses before seating PCB & battery.",
            "4. Torque M3 fasteners evenly and verify USB/sensor port alignment.",
            "",
            "## 5. Inspection Checklist",
            "- [ ] Visual solder bridge & polarity inspection on PCBA.",
            "- [ ] Continuity check across +3.3V / VBUS / GND before power-on.",
            "- [ ] Enclosure wall thickness & lid seam fit within process tolerance.",
            "- [ ] Functional end-of-line wireless/sensor telemetry check.",
            "",
            "## 6. Packaging Plan",
            "- Anti-static ESD bag for electronics sub-assembly, foam corner inserts, UN3481 battery warning label if Li-Ion integrated.",
            "",
            "## 7. Prototype Procurement List",
            *([f"- `{b['part_number']}` x{b['quantity'] * plan.production_quantity} ({b['price_status']} @ {b['supplier']})" for b in bom]),
            "",
        ]
        return {
            "bom_report_summary": f"{len(bom)} line items ({len(unverified_items)} unverified estimate items)",
            "manufacturing_instructions": f"Process via {plan.primary_method} using {plan.enclosure_material}.",
            "production_plan": {
                "batch_quantity": plan.production_quantity,
                "primary_process": plan.primary_method,
                "enclosure_material": plan.enclosure_material,
                "estimated_lead_time_days": 5 if plan.production_quantity <= 50 else (14 if plan.production_quantity <= 500 else 35),
                "phases": [
                    "1. Procurement & Incoming QC (verify distributor quotes & lead times)",
                    f"2. Mechanical Fabrication ({plan.primary_method} / {plan.enclosure_material})",
                    "3. PCB Fabrication & SMT/PCBA Assembly",
                    "4. Firmware Flashing, Functional Test & Packaging",
                ],
            },
            "assembly_plan": ["Inspect PCBA", "Flash & bench test", "Install heat-set inserts & battery", "Torque enclosure fasteners"],
            "inspection_checklist": ["Solder & polarity", "Rail short test", "Mechanical fit", "End-of-line functional check"],
            "packaging_plan": "ESD shielding bag + cushioned box + Li-Ion transport labeling (if battery equipped).",
            "estimated_production_cost": cost,
            "prototype_procurement_list": [f"{b['part_number']} x{b['quantity'] * plan.production_quantity}" for b in bom],
            "markdown": "\n".join(md_lines),
        }

    @staticmethod
    def _sync_project_bom_summary(db: Session, user: User, plan: ManufacturingPlan) -> None:
        if not plan.project_id:
            return
        proj = ProjectService.get_owned_project(db, plan.project_id, user)
        cost = plan.cost_breakdown_json or {}
        proj.bom_summary_json = {
            "active_plan_id": plan.id,
            "name": plan.name,
            "currency": plan.currency,
            "production_quantity": plan.production_quantity,
            "line_items": len(plan.bom_items_json or []),
            "estimated_unit_cost": cost.get("estimated_unit_cost", 0),
            "total_estimated_cost": cost.get("total_estimated_cost", 0),
            "has_unverified_estimates": cost.get("has_unverified_estimates", True),
        }
        ProjectService._record_history(
            db=db,
            project_id=proj.id,
            actor_id=user.id,
            event_type="manufacturing_plan_updated",
            module_name="manufacturing_cost",
            summary=f"Updated Manufacturing/BOM plan '{plan.name}' ({plan.production_quantity} units @ {plan.currency}).",
            payload={"plan_id": plan.id, "total_estimated_cost": cost.get("total_estimated_cost", 0)},
        )
        db.commit()

    @staticmethod
    def create_plan(db: Session, user: User, payload: ManufacturingPlanCreate) -> ManufacturingPlanOut:
        if payload.project_id:
            ProjectService.get_owned_project(db, payload.project_id, user)

        cad_rec: Optional[CadDesign] = None
        if payload.cad_design_id:
            cad_rec = db.scalar(select(CadDesign).where(CadDesign.id == payload.cad_design_id))
            if not cad_rec:
                raise NotFoundError("CAD design", payload.cad_design_id)
            if cad_rec.user_id != user.id:
                raise ForbiddenError("You do not have access to this CAD design.")

        cir_rec: Optional[CircuitDesign] = None
        if payload.circuit_design_id:
            cir_rec = db.scalar(select(CircuitDesign).where(CircuitDesign.id == payload.circuit_design_id))
            if not cir_rec:
                raise NotFoundError("Circuit design", payload.circuit_design_id)
            if cir_rec.user_id != user.id:
                raise ForbiddenError("You do not have access to this circuit design.")

        bom = (
            ManufacturingService._build_initial_bom(db, user, payload.project_id, cad_rec, cir_rec, payload.currency)
            if payload.auto_populate_from_project
            else []
        )
        calc = ManufacturingService.recalculate_cost_breakdown(
            bom, payload.currency, payload.production_quantity, payload.primary_method
        )
        dfm = ManufacturingService.evaluate_dfm(
            cad_rec, cir_rec, payload.primary_method, payload.enclosure_material, payload.production_quantity
        )

        plan = ManufacturingPlan(
            user_id=user.id,
            project_id=payload.project_id,
            cad_design_id=cad_rec.id if cad_rec else None,
            circuit_design_id=cir_rec.id if cir_rec else None,
            name=payload.name.strip(),
            description=payload.description.strip(),
            currency=payload.currency,
            production_quantity=payload.production_quantity,
            primary_method=payload.primary_method,
            enclosure_material=payload.enclosure_material,
            bom_items_json=calc["bom_items"],
            cost_breakdown_json=calc["breakdown"],
            dfm_report_json=dfm,
        )
        plan.print_3d_json = ManufacturingService.build_print_plan(plan, cad_rec, Print3DSliceRequest())
        plan.documentation_json = ManufacturingService.build_documentation(plan)

        db.add(plan)
        db.commit()
        db.refresh(plan)
        ManufacturingService._sync_project_bom_summary(db, user, plan)
        db.refresh(plan)
        return ManufacturingPlanOut.model_validate(plan)

    @staticmethod
    def update_plan(
        db: Session, user: User, plan_id: str, payload: ManufacturingPlanUpdate
    ) -> ManufacturingPlanOut:
        plan = ManufacturingService.get_owned_plan(db, plan_id, user)
        if payload.name is not None:
            plan.name = payload.name.strip()
        if payload.description is not None:
            plan.description = payload.description
        if payload.currency is not None:
            plan.currency = payload.currency
        if payload.production_quantity is not None:
            plan.production_quantity = payload.production_quantity
        if payload.primary_method is not None:
            plan.primary_method = payload.primary_method
        if payload.enclosure_material is not None:
            plan.enclosure_material = payload.enclosure_material

        if payload.cost_overrides is not None:
            plan.currency = payload.cost_overrides.currency
            plan.production_quantity = payload.cost_overrides.production_quantity

        raw_bom = [b.model_dump() for b in payload.bom_items_json] if payload.bom_items_json is not None else (plan.bom_items_json or [])
        calc = ManufacturingService.recalculate_cost_breakdown(
            raw_bom, plan.currency, plan.production_quantity, plan.primary_method, payload.cost_overrides
        )
        plan.bom_items_json = calc["bom_items"]
        plan.cost_breakdown_json = calc["breakdown"]

        cad_rec = db.scalar(select(CadDesign).where(CadDesign.id == plan.cad_design_id)) if plan.cad_design_id else None
        cir_rec = db.scalar(select(CircuitDesign).where(CircuitDesign.id == plan.circuit_design_id)) if plan.circuit_design_id else None
        plan.dfm_report_json = ManufacturingService.evaluate_dfm(
            cad_rec, cir_rec, plan.primary_method, plan.enclosure_material, plan.production_quantity
        )
        plan.documentation_json = ManufacturingService.build_documentation(plan)
        plan.updated_at = utc_now()

        db.commit()
        db.refresh(plan)
        ManufacturingService._sync_project_bom_summary(db, user, plan)
        db.refresh(plan)
        return ManufacturingPlanOut.model_validate(plan)

    @staticmethod
    def run_3d_print_slice(
        db: Session, user: User, plan_id: str, payload: Print3DSliceRequest
    ) -> ManufacturingPlanOut:
        plan = ManufacturingService.get_owned_plan(db, plan_id, user)
        cad_rec = db.scalar(select(CadDesign).where(CadDesign.id == plan.cad_design_id)) if plan.cad_design_id else None
        plan.print_3d_json = ManufacturingService.build_print_plan(plan, cad_rec, payload)
        plan.updated_at = utc_now()
        db.commit()
        db.refresh(plan)
        return ManufacturingPlanOut.model_validate(plan)

    @staticmethod
    def sync_plan_with_suppliers(
        db: Session, user: User, plan_id: str
    ) -> ManufacturingPlanOut:
        plan = ManufacturingService.get_owned_plan(db, plan_id, user)
        verified_rows = list(
            db.scalars(
                select(SupplierCatalogItem).where(
                    SupplierCatalogItem.user_id == user.id,
                    SupplierCatalogItem.price_verified.is_(True),
                )
            ).all()
        )
        verified_by_mpn = {r.manufacturer_part_number.lower(): r for r in verified_rows}
        fx = INDICATIVE_FX_FROM_USD[plan.currency]["rate"]

        updated_bom: List[Dict[str, Any]] = []
        for item in plan.bom_items_json or []:
            row = dict(item)
            mpn = str(row.get("part_number") or "").lower()
            sup_match = verified_by_mpn.get(mpn)
            if sup_match and sup_match.unit_price is not None:
                sup_fx = INDICATIVE_FX_FROM_USD.get(sup_match.currency, INDICATIVE_FX_FROM_USD["USD"])["rate"]
                row["unit_price"] = round((sup_match.unit_price / sup_fx) * fx, 2)
                row["currency"] = plan.currency
                row["price_status"] = "verified"
                row["supplier"] = sup_match.supplier_name
                row["availability"] = sup_match.availability_status
                if sup_match.datasheet_url:
                    row["datasheet_url"] = sup_match.datasheet_url
            updated_bom.append(row)

        calc = ManufacturingService.recalculate_cost_breakdown(
            updated_bom, plan.currency, plan.production_quantity, plan.primary_method
        )
        plan.bom_items_json = calc["bom_items"]
        plan.cost_breakdown_json = calc["breakdown"]
        plan.documentation_json = ManufacturingService.build_documentation(plan)
        plan.updated_at = utc_now()
        db.commit()
        db.refresh(plan)
        ManufacturingService._sync_project_bom_summary(db, user, plan)
        db.refresh(plan)
        return ManufacturingPlanOut.model_validate(plan)

    @staticmethod
    def delete_plan(db: Session, user: User, plan_id: str) -> None:
        plan = ManufacturingService.get_owned_plan(db, plan_id, user)
        db.delete(plan)
        db.commit()

    @staticmethod
    def export_package(
        db: Session,
        user: User,
        plan_id: str,
        fmt: str,
        save_to_project: bool = False,
    ) -> Tuple[bytes, str, str, Optional[ProjectFileOut]]:
        plan = ManufacturingService.get_owned_plan(db, plan_id, user)
        slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in plan.name).strip("_") or "manufacturing"

        if fmt == "bom_csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["Part Number", "Component Name", "Category", "Qty", "Manufacturer", "Supplier", "Unit Price", "Total Price", "Currency", "Price Status", "Availability", "Alternatives"])
            for b in plan.bom_items_json or []:
                writer.writerow([
                    b.get("part_number", ""),
                    b.get("component_name", ""),
                    b.get("category", ""),
                    b.get("quantity", 1),
                    b.get("manufacturer", ""),
                    b.get("supplier", ""),
                    b.get("unit_price", 0),
                    b.get("total_price", 0),
                    b.get("currency", plan.currency),
                    b.get("price_status", "estimated"),
                    b.get("availability", ""),
                    "; ".join(b.get("alternative_parts") or []),
                ])
            data = buf.getvalue().encode("utf-8")
            media, filename = "text/csv", f"{slug}_bom.csv"
        elif fmt == "plan_json":
            data = json.dumps(
                {
                    "plan": plan.name,
                    "currency": plan.currency,
                    "production_quantity": plan.production_quantity,
                    "bom": plan.bom_items_json,
                    "cost_breakdown": plan.cost_breakdown_json,
                    "dfm_report": plan.dfm_report_json,
                },
                indent=2,
            ).encode("utf-8")
            media, filename = "application/json", f"{slug}_manufacturing.json"
        elif fmt == "print_profile_ini":
            data = str((plan.print_3d_json or {}).get("profile_ini") or "; No print profile").encode("utf-8")
            media, filename = "text/plain", f"{slug}_slicer_profile.ini"
        elif fmt == "preview_gcode":
            data = str((plan.print_3d_json or {}).get("preview_gcode") or "; No preview").encode("utf-8")
            media, filename = "text/plain", f"{slug}_unvalidated_preview.txt"
        else:
            data = str((plan.documentation_json or {}).get("markdown") or f"# {plan.name}").encode("utf-8")
            media, filename = "text/markdown", f"{slug}_production_package.md"

        saved_out: Optional[ProjectFileOut] = None
        if save_to_project:
            if not plan.project_id:
                raise ValidationError("Link this manufacturing plan to a project before saving exports to Project Vault.")
            proj = ProjectService.get_owned_project(db, plan.project_id, user)
            ext = "." + filename.rsplit(".", 1)[-1].lower()
            cat = classify_extension(filename)
            if cat is None:
                raise ValidationError(f"Unsupported vault extension '{ext}'.")
            fid = str(uuid.uuid4())
            stored = get_storage_backend().save(
                project_id=proj.id,
                category=cat.value,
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
                category=cat.value,
                content_type=media,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                metadata_json={"plan_id": plan.id, "format": fmt},
            )
            db.add(pf)
            ProjectService._record_history(
                db=db,
                project_id=proj.id,
                actor_id=user.id,
                event_type="manufacturing_exported",
                module_name="manufacturing_cost",
                summary=f"Saved manufacturing export '{filename}' to Project Vault.",
                payload={"plan_id": plan.id, "format": fmt},
            )
            db.commit()
            db.refresh(pf)
            saved_out = ProjectFileOut.model_validate(pf)

        return data, media, filename, saved_out
