import json
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, ServiceUnavailableError, ValidationError
from app.db.base import utc_now
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.integrations.storage.base import classify_extension
from app.integrations.storage.local import get_storage_backend
from app.models.cad_design import CadDesign, CadDesignVersion
from app.models.file import ProjectFile
from app.models.user import User
from app.schemas.cad_design import (
    COMPONENT_TYPES,
    CadDesignCreate,
    CadDesignDuplicateRequest,
    CadDesignListResponse,
    CadDesignOut,
    CadDesignUpdate,
    CadExportRequest,
    CadGenerateRequest,
    CadVersionCreateRequest,
    CadVersionOut,
)
from app.schemas.file import ProjectFileOut
from app.services.cad_geometry_service import (
    MATERIAL_LIBRARY,
    analyze_scene,
    export_3mf,
    export_freecad_macro,
    export_glb,
    export_obj,
    export_openscad,
    export_stl_binary,
)
from app.services.cad_tools_service import CadToolIntegrationService
from app.services.project_context_service import ProjectContextService
from app.services.project_service import ProjectService


def _default_scene(params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = params or {}
    l = float(p.get("length", 86.0))
    w = float(p.get("width", 54.0))
    h = float(p.get("height", 24.0))
    wall = float(p.get("wall_thickness", 2.4))
    enclosure_id = str(uuid.uuid4())
    pcb_id = str(uuid.uuid4())
    return {
        "layers": [
            {"id": "enclosure", "name": "Enclosure", "visible": True, "locked": False},
            {"id": "electronics", "name": "Electronics", "visible": True, "locked": False},
            {"id": "fasteners", "name": "Fasteners & Hardware", "visible": True, "locked": False},
        ],
        "camera": {"mode": "perspective", "position": [135, 95, 135], "target": [0, 0, 0]},
        "render_settings": {
            "background_preset": "obsidian",
            "environment_lighting": "studio",
            "shadows": True,
            "wireframe": False,
        },
        "parts": [
            {
                "id": enclosure_id,
                "name": "Primary Enclosure Shell",
                "component_type": "enclosure",
                "parent_id": None,
                "layer": "enclosure",
                "visible": True,
                "transform": {"position": [0.0, 0.0, 0.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]},
                "params": {
                    "length": l,
                    "width": w,
                    "height": h,
                    "wall_thickness": wall,
                    "mounting_points": 4,
                    "hole_positions": [[-(l / 2 - 6), -(w / 2 - 6)], [l / 2 - 6, w / 2 - 6]],
                },
                "tolerance_mm": float(p.get("tolerance_mm", 0.2)),
                "material_id": "abs_plastic",
                "color": "#1e293b",
                "metalness": 0.15,
                "roughness": 0.45,
                "joint": {"type": "fixed", "axis": "y", "min_limit": 0, "max_limit": 0, "current_value": 0},
            },
            {
                "id": pcb_id,
                "name": "Main Control PCB",
                "component_type": "pcb_board",
                "parent_id": enclosure_id,
                "layer": "electronics",
                "visible": True,
                "transform": {"position": [0.0, -h * 0.2, 0.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]},
                "params": {
                    "length": max(l - 2 * wall - 4.0, 12.0),
                    "width": max(w - 2 * wall - 4.0, 12.0),
                    "thickness": 1.6,
                    "height": 1.6,
                },
                "tolerance_mm": 0.15,
                "material_id": "fr4_pcb",
                "color": "#065f46",
                "metalness": 0.25,
                "roughness": 0.45,
                "joint": {"type": "fixed", "axis": "y", "min_limit": 0, "max_limit": 0, "current_value": 0},
            },
        ],
    }


def _normalize_scene(scene_json: Dict[str, Any]) -> Dict[str, Any]:
    if not scene_json or not isinstance(scene_json.get("parts"), list):
        return _default_scene()
    base = _default_scene()
    return {
        "layers": scene_json.get("layers") or base["layers"],
        "camera": scene_json.get("camera") or base["camera"],
        "render_settings": scene_json.get("render_settings") or base["render_settings"],
        "parts": scene_json["parts"],
    }


def _extract_json_dict(raw: str) -> Dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        brace = re.search(r"\{[\s\S]*\}", raw)
        candidate = brace.group(0) if brace else None
    if not candidate:
        return {}
    try:
        obj = json.loads(candidate)
        return obj if isinstance(obj, dict) else {}
    except ValueError:
        return {}


class CadStudioService:
    """Manages Step 4 3D/CAD scenes, parametric generation, analysis, versioning & export."""

    @staticmethod
    def get_owned_design(db: Session, design_id: str, user: User) -> CadDesign:
        record = db.scalar(select(CadDesign).where(CadDesign.id == design_id))
        if record is None:
            raise NotFoundError("CadDesign", design_id)
        if record.user_id != user.id:
            raise ForbiddenError("You do not have access to this 3D CAD design.")
        return record

    @staticmethod
    def _sync_project_cad_metadata(db: Session, user: User, design: CadDesign) -> None:
        if not design.project_id:
            return
        project = ProjectService.get_owned_project(db, design.project_id, user)
        project.cad_metadata_json = {
            **project.cad_metadata_json,
            "active_design_id": design.id,
            "active_design_name": design.name,
            "version": design.version,
            "unit": design.unit,
            "analysis": design.analysis_json,
            "updated_at": utc_now().isoformat(),
        }
        project.updated_at = utc_now()

    @staticmethod
    def list_designs(
        db: Session,
        user: User,
        project_id: Optional[str] = None,
    ) -> CadDesignListResponse:
        stmt = select(CadDesign).where(CadDesign.user_id == user.id)
        if project_id:
            ProjectService.get_owned_project(db, project_id, user)
            stmt = stmt.where(CadDesign.project_id == project_id)
        stmt = stmt.order_by(CadDesign.updated_at.desc())
        rows = list(db.scalars(stmt).all())
        return CadDesignListResponse(
            items=[CadDesignOut.model_validate(r) for r in rows],
            total=len(rows),
        )

    @staticmethod
    def create_design(
        db: Session,
        user: User,
        payload: CadDesignCreate,
        generation_meta: Optional[Dict[str, Any]] = None,
    ) -> CadDesignOut:
        if payload.project_id:
            ProjectService.get_owned_project(db, payload.project_id, user)
        normalized = _normalize_scene(payload.scene_json)
        analysis = analyze_scene(normalized)

        design = CadDesign(
            user_id=user.id,
            project_id=payload.project_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            unit=payload.unit,
            version=1,
            scene_json=normalized,
            analysis_json=analysis,
            generation_meta_json=generation_meta
            or {
                "method": "parametric_studio",
                "limitations": "Approximate mesh CAD representation; requires dimensional sign-off before tooling.",
                "manufacturing_validated": False,
            },
        )
        db.add(design)
        db.flush()
        db.add(
            CadDesignVersion(
                design_id=design.id,
                version_number=1,
                commit_note=payload.commit_note.strip() or "Initial CAD design",
                scene_json=normalized,
                analysis_json=analysis,
            )
        )
        if design.project_id:
            CadStudioService._sync_project_cad_metadata(db, user, design)
            ProjectService._record_history(
                db=db,
                project_id=design.project_id,
                actor_id=user.id,
                event_type="cad_design_created",
                module_name="cad_engineering",
                summary=f"Created 3D CAD design '{design.name}' (v1).",
                payload={"design_id": design.id},
            )
        db.commit()
        db.refresh(design)
        return CadDesignOut.model_validate(design)

    @staticmethod
    def update_design(
        db: Session,
        user: User,
        design_id: str,
        payload: CadDesignUpdate,
    ) -> CadDesignOut:
        design = CadStudioService.get_owned_design(db, design_id, user)
        if payload.name is not None:
            design.name = payload.name.strip()
        if payload.description is not None:
            design.description = payload.description.strip()
        if payload.project_id is not None:
            if payload.project_id:
                ProjectService.get_owned_project(db, payload.project_id, user)
            design.project_id = payload.project_id or None
        if payload.scene_json is not None:
            design.scene_json = _normalize_scene(payload.scene_json)
            design.analysis_json = analyze_scene(design.scene_json)

        if payload.create_version_snapshot:
            design.version += 1
            db.add(
                CadDesignVersion(
                    design_id=design.id,
                    version_number=design.version,
                    commit_note=payload.commit_note.strip() or f"Revision v{design.version}",
                    scene_json=design.scene_json,
                    analysis_json=design.analysis_json,
                )
            )
        design.updated_at = utc_now()
        CadStudioService._sync_project_cad_metadata(db, user, design)
        db.commit()
        db.refresh(design)
        return CadDesignOut.model_validate(design)

    @staticmethod
    def duplicate_design(
        db: Session,
        user: User,
        design_id: str,
        payload: CadDesignDuplicateRequest,
    ) -> CadDesignOut:
        source = CadStudioService.get_owned_design(db, design_id, user)
        target_project_id = payload.project_id if payload.project_id is not None else source.project_id
        if target_project_id:
            ProjectService.get_owned_project(db, target_project_id, user)
        copy_name = (payload.name or f"{source.name} (Copy)").strip()[:200]
        dup = CadDesign(
            user_id=user.id,
            project_id=target_project_id,
            parent_design_id=source.id,
            name=copy_name,
            description=source.description,
            unit=source.unit,
            version=1,
            scene_json=source.scene_json,
            analysis_json=source.analysis_json,
            generation_meta_json={**source.generation_meta_json, "duplicated_from": source.id},
        )
        db.add(dup)
        db.flush()
        db.add(
            CadDesignVersion(
                design_id=dup.id,
                version_number=1,
                commit_note=f"Duplicated from '{source.name}' v{source.version}",
                scene_json=dup.scene_json,
                analysis_json=dup.analysis_json,
            )
        )
        if dup.project_id:
            CadStudioService._sync_project_cad_metadata(db, user, dup)
        db.commit()
        db.refresh(dup)
        return CadDesignOut.model_validate(dup)

    @staticmethod
    def list_versions(db: Session, user: User, design_id: str) -> List[CadVersionOut]:
        design = CadStudioService.get_owned_design(db, design_id, user)
        rows = list(
            db.scalars(
                select(CadDesignVersion)
                .where(CadDesignVersion.design_id == design.id)
                .order_by(CadDesignVersion.version_number.desc())
            ).all()
        )
        return [CadVersionOut.model_validate(v) for v in rows]

    @staticmethod
    def create_version(
        db: Session,
        user: User,
        design_id: str,
        payload: CadVersionCreateRequest,
    ) -> CadVersionOut:
        design = CadStudioService.get_owned_design(db, design_id, user)
        design.version += 1
        snap = CadDesignVersion(
            design_id=design.id,
            version_number=design.version,
            commit_note=payload.commit_note.strip(),
            scene_json=design.scene_json,
            analysis_json=design.analysis_json,
        )
        db.add(snap)
        design.updated_at = utc_now()
        CadStudioService._sync_project_cad_metadata(db, user, design)
        db.commit()
        db.refresh(snap)
        return CadVersionOut.model_validate(snap)

    @staticmethod
    def restore_version(
        db: Session,
        user: User,
        design_id: str,
        version_id: str,
    ) -> CadDesignOut:
        design = CadStudioService.get_owned_design(db, design_id, user)
        snap = db.scalar(
            select(CadDesignVersion).where(
                CadDesignVersion.id == version_id,
                CadDesignVersion.design_id == design.id,
            )
        )
        if snap is None:
            raise NotFoundError("CadDesignVersion", version_id)
        design.scene_json = snap.scene_json
        design.analysis_json = analyze_scene(snap.scene_json)
        design.version += 1
        db.add(
            CadDesignVersion(
                design_id=design.id,
                version_number=design.version,
                commit_note=f"Restored from v{snap.version_number}",
                scene_json=design.scene_json,
                analysis_json=design.analysis_json,
            )
        )
        design.updated_at = utc_now()
        CadStudioService._sync_project_cad_metadata(db, user, design)
        db.commit()
        db.refresh(design)
        return CadDesignOut.model_validate(design)

    @staticmethod
    def delete_design(db: Session, user: User, design_id: str) -> None:
        design = CadStudioService.get_owned_design(db, design_id, user)
        db.delete(design)
        db.commit()

    @staticmethod
    def analyze_design(db: Session, user: User, design_id: str) -> CadDesignOut:
        design = CadStudioService.get_owned_design(db, design_id, user)
        design.analysis_json = analyze_scene(design.scene_json)
        design.updated_at = utc_now()
        CadStudioService._sync_project_cad_metadata(db, user, design)
        db.commit()
        db.refresh(design)
        return CadDesignOut.model_validate(design)

    @staticmethod
    def export_bytes(
        design: CadDesign,
        fmt: str,
        explode_factor: float = 0.0,
    ) -> Tuple[bytes, str, str]:
        safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", design.name).strip("_") or "barbarik_design"
        if fmt == "stl":
            return export_stl_binary(design.scene_json, explode_factor), "model/stl", f"{safe_slug}_v{design.version}.stl"
        if fmt == "obj":
            return export_obj(design.scene_json, explode_factor), "text/plain", f"{safe_slug}_v{design.version}.obj"
        if fmt == "glb":
            return export_glb(design.scene_json, explode_factor), "model/gltf-binary", f"{safe_slug}_v{design.version}.glb"
        if fmt == "3mf":
            return export_3mf(design.scene_json, explode_factor), "application/vnd.ms-package.3dmanufacturing-3dmodel+xml", f"{safe_slug}_v{design.version}.3mf"
        if fmt == "scad":
            return export_openscad(design.scene_json, design.name).encode("utf-8"), "text/plain", f"{safe_slug}_v{design.version}.scad"
        if fmt == "fcmacro":
            return export_freecad_macro(design.scene_json, design.name).encode("utf-8"), "text/x-python", f"{safe_slug}_v{design.version}.FCMacro"
        if fmt == "json":
            payload = {
                "format": "barbarik3d/v1",
                "name": design.name,
                "unit": design.unit,
                "version": design.version,
                "scene_json": design.scene_json,
                "analysis_json": design.analysis_json,
            }
            return json.dumps(payload, indent=2).encode("utf-8"), "application/json", f"{safe_slug}_v{design.version}.barbarik3d.json"
        if fmt == "step":
            macro = export_freecad_macro(design.scene_json, design.name)
            data = CadToolIntegrationService.convert_macro_to_step(macro)
            return data, "application/step", f"{safe_slug}_v{design.version}.step"
        raise ValidationError(f"Unsupported export format '{fmt}'.")

    @staticmethod
    def save_export_to_project(
        db: Session,
        user: User,
        design_id: str,
        payload: CadExportRequest,
    ) -> ProjectFileOut:
        design = CadStudioService.get_owned_design(db, design_id, user)
        if not design.project_id:
            raise ValidationError("Bind this CAD design to a project before saving exports to the Project Vault.")
        project = ProjectService.get_owned_project(db, design.project_id, user)
        data, media_type, filename = CadStudioService.export_bytes(
            design, payload.format, payload.explode_factor
        )
        ext = f".{filename.rsplit('.', 1)[-1].lower()}"
        category = classify_extension(filename)
        if category is None:
            raise ValidationError(f"Extension '{ext}' is not configured in storage categories.")

        file_id = str(uuid.uuid4())
        stored = get_storage_backend().save(
            project_id=project.id,
            category=category.value,
            file_id=file_id,
            extension=ext,
            data=data,
        )
        rec = ProjectFile(
            id=file_id,
            project_id=project.id,
            uploaded_by=user.id,
            original_filename=filename,
            storage_key=stored.storage_key,
            storage_backend=stored.backend,
            category=category.value,
            content_type=media_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            metadata_json={"cad_design_id": design.id, "version": design.version, "format": payload.format},
        )
        db.add(rec)
        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="cad_exported",
            module_name="cad_engineering",
            summary=f"Exported CAD '{filename}' ({stored.size_bytes} bytes) from '{design.name}'.",
            payload={"design_id": design.id, "format": payload.format, "file_id": file_id},
        )
        db.commit()
        db.refresh(rec)
        return ProjectFileOut.model_validate(rec)

    @staticmethod
    async def generate_3d_scene(
        db: Session,
        user: User,
        payload: CadGenerateRequest,
    ) -> CadDesignOut:
        """Execute parametric, AI-assisted, sketch-to-3D, modification, or external 3D pipelines honestly."""
        if payload.mode in ("text_to_3d_external", "image_to_3d_external"):
            caps = CadToolIntegrationService.detect_capabilities()["external_3d_ai_providers"]
            if not (caps["meshy"]["configured"] or caps["tripo"]["configured"]):
                raise ServiceUnavailableError(
                    "External Text-to-3D / Image-to-3D mesh services (Meshy / Tripo) are not configured. "
                    "Set MESHY_API_KEY or TRIPO_API_KEY in backend/.env, or use Parametric / AI-Assisted Parametric CAD generation.",
                    code="EXTERNAL_3D_PROVIDER_NOT_CONFIGURED",
                    details={"providers": caps},
                )

        if payload.mode == "parametric":
            scene = _default_scene(payload.params)
            name = (payload.name or f"Parametric Enclosure ({payload.params.get('length', 86)}x{payload.params.get('width', 54)}mm)").strip()[:200]
            return CadStudioService.create_design(
                db,
                user,
                CadDesignCreate(
                    name=name,
                    description=payload.prompt,
                    project_id=payload.project_id,
                    scene_json=scene,
                    commit_note="Generated via Parametric CAD Builder",
                ),
                generation_meta={
                    "method": "parametric_cad_builder",
                    "limitations": "Parametric primitive & component assembly. Requires tolerance/DFM check before manufacturing.",
                    "manufacturing_validated": False,
                },
            )

        # AI-assisted parametric, Sketch-to-3D, or Modify Existing using configured LLM provider
        settings = get_settings()
        provider = get_ai_provider(settings)
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Configure an API key in backend/.env for AI-assisted 3D / Sketch-to-3D generation, or use Parametric mode.",
                code="AI_PROVIDER_NOT_CONFIGURED",
                details={"provider": provider.provider_name, "hint": provider.setup_hint()},
            )

        base_scene_block = ""
        base_design: Optional[CadDesign] = None
        if payload.mode == "modify_existing" and payload.base_design_id:
            base_design = CadStudioService.get_owned_design(db, payload.base_design_id, user)
            base_scene_block = f"\nEXISTING SCENE TO MODIFY:\n{json.dumps(base_design.scene_json)[:6000]}"

        project_context = ProjectContextService.build_project_context_block(
            db=db, user=user, project_id=payload.project_id, query=payload.prompt
        )
        attachments: List[Dict[str, str]] = []
        if payload.image_base64 and payload.image_mime_type:
            attachments.append(
                {
                    "filename": "concept_sketch.png",
                    "mime_type": payload.image_mime_type,
                    "base64_data": payload.image_base64,
                }
            )

        sys_prompt = (
            "You are BARBARIK AI's Parametric 3D CAD Architect (Step 4).\n"
            "Generate an editable parametric assembly scene JSON using millimeters (mm).\n"
            f"Allowed component_type values: {', '.join(COMPONENT_TYPES)}.\n"
            f"Allowed material_id values: {', '.join(MATERIAL_LIBRARY.keys())}.\n"
            "Never claim a generated layout is manufacturing-ready or FEA-validated.\n"
            f"{project_context}"
        )
        usr_prompt = (
            f"Mode: {payload.mode}\n"
            f"Design Request: {payload.prompt}\n"
            f"Parameter Hints: {json.dumps(payload.params)}"
            f"{base_scene_block}\n\n"
            "Respond strictly with JSON inside ```json ... ``` containing:\n"
            "- \"name\": short CAD assembly name\n"
            "- \"parts\": array of 2 to 12 mechanical/enclosure parts, each with:\n"
            "  id (string), name (string), component_type, parent_id (null or parent id), layer (enclosure|electronics|fasteners),\n"
            "  visible (true), transform ({position:[x,y,z], rotation:[rx,ry,rz], scale:[1,1,1]}),\n"
            "  params ({length,width,height,thickness,diameter,wall_thickness,teeth,bore_diameter,mounting_points}),\n"
            "  tolerance_mm (0.2), material_id, color (hex), joint ({type:\"fixed\"|\"revolute\"|\"slider\", axis:\"x\"|\"y\"|\"z\", min_limit:-45, max_limit:45, current_value:0})."
        )

        res = await provider.generate(
            AIRequest(
                prompt=usr_prompt,
                system_prompt=sys_prompt,
                attachments=attachments,
                temperature=0.25,
                max_tokens=3072,
                timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            )
        )
        parsed = _extract_json_dict(res.content)
        parts = parsed.get("parts")
        if not isinstance(parts, list) or not parts:
            raise ServiceUnavailableError(
                "AI provider did not return valid parametric 3D assembly parts JSON.",
                code="AI_INVALID_RESPONSE",
                details={"provider": res.provider},
            )

        scene = _normalize_scene({"parts": parts})
        meta = {
            "method": payload.mode,
            "provider": res.provider,
            "model": res.model,
            "limitations": (
                "AI-assisted parametric approximation from text/sketch. Dimensions, wall thicknesses, "
                "clearances, and tolerances must be verified by an engineer before fabrication."
            ),
            "manufacturing_validated": False,
        }

        if base_design is not None:
            return CadStudioService.update_design(
                db,
                user,
                base_design.id,
                CadDesignUpdate(
                    scene_json=scene,
                    create_version_snapshot=True,
                    commit_note=f"AI modification: {payload.prompt[:120]}",
                ),
            )

        return CadStudioService.create_design(
            db,
            user,
            CadDesignCreate(
                name=str(payload.name or parsed.get("name") or payload.prompt[:60]).strip()[:200],
                description=payload.prompt,
                project_id=payload.project_id,
                scene_json=scene,
                commit_note=f"Generated via {payload.mode} ({res.provider})",
            ),
            generation_meta=meta,
        )
