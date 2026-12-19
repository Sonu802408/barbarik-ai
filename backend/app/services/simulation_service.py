import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    BarbarikError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationError,
)
from app.db.base import utc_now
from app.integrations.ai.base import AIRequest
from app.integrations.ai.registry import get_ai_provider
from app.integrations.storage.base import classify_extension
from app.integrations.storage.local import get_storage_backend
from app.models.cad_design import CadDesign
from app.models.electronics import CircuitDesign
from app.models.file import ProjectFile
from app.models.simulation import SimulationRun
from app.models.user import User
from app.schemas.file import ProjectFileOut
from app.schemas.simulation import (
    SimulationAiExplainRequest,
    SimulationAiRecommendRequest,
    SimulationCompareRequest,
    SimulationCompareResponse,
    SimulationCreateRequest,
    SimulationListResponse,
    SimulationRunOut,
)
from app.services.project_context_service import ProjectContextService
from app.services.project_service import ProjectService
from app.services.simulation_engines import (
    SimulationCancelledError,
    probe_simulation_capabilities,
    run_electronics_simulation,
    run_environmental_simulation,
    run_mechanical_simulation,
    run_motion_physics_simulation,
    run_robotics_simulation,
    run_thermal_simulation,
)


def _format_report_markdown(run: SimulationRun) -> str:
    rep = run.report_json or {}
    lines = [
        f"# Simulation Report: {run.name}",
        "",
        f"- **Run ID**: `{run.id}`",
        f"- **Domain**: `{run.domain}` / `{run.simulation_type}`",
        f"- **Status**: `{run.status}` (`{run.progress_pct}%`)",
        f"- **Actual Solver**: {run.actual_solver}",
        f"- **Execution Mode**: `{run.execution_mode}` (`ran_real_solver={run.ran_real_solver}`)",
        f"- **Project ID**: `{run.project_id or 'standalone'}`",
        f"- **Linked CAD Design**: `{run.cad_design_id or 'none'}` (v{run.cad_version or '-'})",
        f"- **Linked Circuit Design**: `{run.circuit_design_id or 'none'}` (v{run.circuit_version or '-'})",
        "",
        "## Summary",
        str(rep.get("summary") or "No summary recorded."),
        "",
        "## Results",
        "```json",
        json.dumps(rep.get("results") or {}, indent=2),
        "```",
        "",
        "## Input Assumptions",
        "```json",
        json.dumps(rep.get("input_assumptions") or {}, indent=2),
        "```",
        "",
        "## Warnings",
        *([f"- {w}" for w in (rep.get("warnings") or [])] or ["- None"]),
        "",
        "## Failed Conditions",
        *([f"- {f}" for f in (rep.get("failed_conditions") or [])] or ["- None"]),
        "",
        "## Recommended Design Changes",
        *([f"- {r}" for r in (rep.get("recommended_design_changes") or [])] or ["- None"]),
        "",
    ]
    return "\n".join(lines)


class SimulationService:
    """Lifecycle, persistence, cancellation, exports, and AI assistance for Step 6 simulations."""

    @staticmethod
    def get_capabilities() -> Dict[str, Any]:
        return probe_simulation_capabilities()

    @staticmethod
    def get_owned_run(db: Session, run_id: str, user: User) -> SimulationRun:
        rec = db.scalar(select(SimulationRun).where(SimulationRun.id == run_id))
        if not rec:
            raise NotFoundError("Simulation run", run_id)
        if rec.user_id != user.id:
            raise ForbiddenError("You do not have access to this simulation run.")
        return rec

    @staticmethod
    def list_runs(
        db: Session,
        user: User,
        project_id: Optional[str] = None,
        domain: Optional[str] = None,
        status: Optional[str] = None,
    ) -> SimulationListResponse:
        stmt = select(SimulationRun).where(SimulationRun.user_id == user.id)
        if project_id:
            stmt = stmt.where(SimulationRun.project_id == project_id)
        if domain:
            stmt = stmt.where(SimulationRun.domain == domain)
        if status:
            stmt = stmt.where(SimulationRun.status == status)
        stmt = stmt.order_by(SimulationRun.created_at.desc())
        rows = list(db.scalars(stmt).all())
        return SimulationListResponse(items=[SimulationRunOut.model_validate(r) for r in rows], total=len(rows))

    @staticmethod
    def _update_project_simulation_summary(db: Session, user: User, run: SimulationRun) -> None:
        if not run.project_id:
            return
        project = ProjectService.get_owned_project(db, run.project_id, user)
        recent = list(
            db.scalars(
                select(SimulationRun)
                .where(SimulationRun.project_id == project.id, SimulationRun.user_id == user.id)
                .order_by(SimulationRun.created_at.desc())
                .limit(12)
            ).all()
        )
        project.simulation_summary_json = {
            "total_runs": len(recent),
            "last_run": {
                "id": run.id,
                "name": run.name,
                "domain": run.domain,
                "simulation_type": run.simulation_type,
                "status": run.status,
                "actual_solver": run.actual_solver,
                "ran_real_solver": run.ran_real_solver,
            },
            "runs": [
                {
                    "id": r.id,
                    "name": r.name,
                    "domain": r.domain,
                    "simulation_type": r.simulation_type,
                    "status": r.status,
                }
                for r in recent
            ],
        }
        ProjectService._record_history(
            db,
            project_id=project.id,
            actor_id=user.id,
            event_type="simulation_run",
            summary=f"Simulation '{run.name}' ({run.domain}/{run.simulation_type}) finished with status: {run.status}",
            module_name="simulation_testing",
            payload={
                "run_id": run.id,
                "solver": run.actual_solver,
                "ran_real_solver": run.ran_real_solver,
            },
        )
        db.commit()

    @staticmethod
    def create_and_run(db: Session, user: User, payload: SimulationCreateRequest) -> SimulationRunOut:
        cad_rec: Optional[CadDesign] = None
        cad_ver = payload.cad_version
        cad_bbox: Optional[List[float]] = None
        cad_parts: Optional[List[Dict[str, Any]]] = None

        circuit_rec: Optional[CircuitDesign] = None
        circuit_ver = payload.circuit_version
        circuit_doc: Optional[Dict[str, Any]] = None

        if payload.project_id:
            ProjectService.get_owned_project(db, payload.project_id, user)

        if payload.cad_design_id:
            cad_rec = db.scalar(select(CadDesign).where(CadDesign.id == payload.cad_design_id))
            if not cad_rec:
                raise NotFoundError("CAD design", payload.cad_design_id)
            if cad_rec.user_id != user.id:
                raise ForbiddenError("You do not have access to this CAD design.")
            cad_ver = cad_ver or cad_rec.version
            cad_parts = list((cad_rec.scene_json or {}).get("parts") or [])
            params = (cad_rec.scene_json or {}).get("parameters") or {}
            if all(k in params for k in ("length", "width", "height")):
                cad_bbox = [float(params["length"]), float(params["width"]), float(params["height"])]

        if payload.circuit_design_id:
            circuit_rec = db.scalar(select(CircuitDesign).where(CircuitDesign.id == payload.circuit_design_id))
            if not circuit_rec:
                raise NotFoundError("Circuit design", payload.circuit_design_id)
            if circuit_rec.user_id != user.id:
                raise ForbiddenError("You do not have access to this circuit design.")
            circuit_ver = circuit_ver or circuit_rec.version
            circuit_doc = circuit_rec.schematic_json or {}

        run = SimulationRun(
            user_id=user.id,
            project_id=payload.project_id,
            cad_design_id=cad_rec.id if cad_rec else None,
            cad_version=cad_ver,
            circuit_design_id=circuit_rec.id if circuit_rec else None,
            circuit_version=circuit_ver,
            name=payload.name.strip(),
            domain=payload.domain,
            simulation_type=payload.simulation_type,
            requested_engine=payload.requested_engine,
            status="running",
            progress_pct=15,
            inputs_json=payload.inputs_json,
            started_at=utc_now(),
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        def _is_cancelled() -> bool:
            db.refresh(run)
            return bool(run.cancel_requested)

        t0 = time.perf_counter()
        try:
            if payload.domain == "electronics":
                out = run_electronics_simulation(
                    payload.simulation_type,
                    payload.requested_engine,
                    payload.inputs_json,
                    circuit_doc,
                    payload.simulate_cancel_at_step,
                    _is_cancelled,
                )
            elif payload.domain == "mechanical":
                out = run_mechanical_simulation(
                    payload.simulation_type,
                    payload.requested_engine,
                    payload.inputs_json,
                    cad_bbox,
                    payload.simulate_cancel_at_step,
                    _is_cancelled,
                )
            elif payload.domain == "thermal":
                out = run_thermal_simulation(
                    payload.simulation_type,
                    payload.inputs_json,
                    payload.simulate_cancel_at_step,
                    _is_cancelled,
                )
            elif payload.domain == "robotics":
                out = run_robotics_simulation(
                    payload.simulation_type,
                    payload.requested_engine,
                    payload.inputs_json,
                    payload.simulate_cancel_at_step,
                    _is_cancelled,
                )
            elif payload.domain == "motion_physics":
                out = run_motion_physics_simulation(
                    payload.simulation_type,
                    payload.inputs_json,
                    cad_parts,
                    payload.simulate_cancel_at_step,
                    _is_cancelled,
                )
            else:
                out = run_environmental_simulation(
                    payload.simulation_type,
                    payload.inputs_json,
                    payload.simulate_cancel_at_step,
                    _is_cancelled,
                )

            run.actual_solver = out["actual_solver"]
            run.execution_mode = out["execution_mode"]
            run.ran_real_solver = out["ran_real_solver"]
            run.assumptions_json = out["assumptions"]
            run.results_json = out["results"]
            run.report_json = out["report"]
            run.logs_json = out["logs"]
            run.artifacts_json = out["artifacts"]
            run.status = "completed"
            run.progress_pct = 100
            run.completed_at = utc_now()
            run.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            db.commit()
            db.refresh(run)
            SimulationService._update_project_simulation_summary(db, user, run)
            db.refresh(run)
            return SimulationRunOut.model_validate(run)

        except SimulationCancelledError as exc:
            run.status = "cancelled"
            run.cancel_requested = True
            run.execution_mode = "cancelled"
            run.ran_real_solver = False
            run.error_message = str(exc)
            run.logs_json = [*(run.logs_json or []), {"step": "cancel", "message": str(exc)}]
            run.completed_at = utc_now()
            run.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            db.commit()
            db.refresh(run)
            SimulationService._update_project_simulation_summary(db, user, run)
            db.refresh(run)
            return SimulationRunOut.model_validate(run)

        except BarbarikError as exc:
            run.status = "failed"
            run.execution_mode = "unavailable" if exc.status_code == 503 else "validation_failed"
            run.ran_real_solver = False
            run.error_message = exc.message
            run.logs_json = [*(run.logs_json or []), {"step": "error", "code": exc.code, "message": exc.message}]
            run.completed_at = utc_now()
            run.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            db.commit()
            db.refresh(run)
            SimulationService._update_project_simulation_summary(db, user, run)
            raise

    @staticmethod
    def cancel_run(db: Session, user: User, run_id: str) -> SimulationRunOut:
        run = SimulationService.get_owned_run(db, run_id, user)
        run.cancel_requested = True
        if run.status in ("queued", "running"):
            run.status = "cancelled"
            run.execution_mode = "cancelled"
            run.error_message = "Simulation cancelled by user request."
            run.logs_json = [*(run.logs_json or []), {"step": "cancel", "message": "User triggered stop control."}]
            run.completed_at = utc_now()
        db.commit()
        db.refresh(run)
        SimulationService._update_project_simulation_summary(db, user, run)
        return SimulationRunOut.model_validate(run)

    @staticmethod
    def delete_run(db: Session, user: User, run_id: str) -> None:
        run = SimulationService.get_owned_run(db, run_id, user)
        db.delete(run)
        db.commit()

    @staticmethod
    def export_artifact(
        db: Session,
        user: User,
        run_id: str,
        fmt: str,
        save_to_project: bool = False,
    ) -> Tuple[bytes, str, str, Optional[ProjectFileOut]]:
        run = SimulationService.get_owned_run(db, run_id, user)
        safe_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in run.name).strip("_") or "simulation"
        artifacts = run.artifacts_json or {}

        if fmt == "report_md":
            content = _format_report_markdown(run).encode("utf-8")
            media, filename = "text/markdown", f"{safe_slug}_report.md"
        elif fmt == "report_json":
            content = json.dumps({"run_id": run.id, "report": run.report_json, "results": run.results_json}, indent=2).encode("utf-8")
            media, filename = "application/json", f"{safe_slug}_report.json"
        elif fmt in artifacts:
            ext_map = {
                "spice_cir": ("text/plain", f"{safe_slug}.cir"),
                "wokwi_json": ("application/json", f"{safe_slug}_wokwi.json"),
                "calculix_inp": ("text/plain", f"{safe_slug}.inp"),
                "freecad_py": ("text/x-python", f"{safe_slug}_freecad_fem.py"),
                "urdf": ("application/xml", f"{safe_slug}.urdf"),
                "sdf": ("application/xml", f"{safe_slug}.sdf"),
            }
            media, filename = ext_map.get(fmt, ("text/plain", f"{safe_slug}.txt"))
            content = str(artifacts[fmt]).encode("utf-8")
        else:
            raise ValidationError(f"Artifact format '{fmt}' was not generated by this simulation domain/type.")

        saved_out: Optional[ProjectFileOut] = None
        if save_to_project:
            if not run.project_id:
                raise ValidationError("Link this simulation run to a project before saving artifacts to the Project Vault.")
            project = ProjectService.get_owned_project(db, run.project_id, user)
            ext = "." + filename.rsplit(".", 1)[-1].lower()
            category = classify_extension(filename)
            if category is None:
                raise ValidationError(f"Extension '{ext}' is not supported by Project Vault storage.")
            fid = str(uuid.uuid4())
            stored = get_storage_backend().save(
                project_id=project.id,
                category=category.value,
                file_id=fid,
                extension=ext,
                data=content,
            )
            pf = ProjectFile(
                id=fid,
                project_id=project.id,
                uploaded_by=user.id,
                original_filename=filename,
                storage_key=stored.storage_key,
                storage_backend=stored.backend,
                category=category.value,
                content_type=media,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                metadata_json={"run_id": run.id, "format": fmt},
            )
            db.add(pf)
            ProjectService._record_history(
                db,
                project_id=project.id,
                actor_id=user.id,
                event_type="simulation_export",
                summary=f"Saved simulation artifact '{filename}' to Project Vault.",
                module_name="simulation_testing",
                payload={"run_id": run.id, "format": fmt},
            )
            db.commit()
            db.refresh(pf)
            saved_out = ProjectFileOut.model_validate(pf)

        return content, media, filename, saved_out

    @staticmethod
    def _require_ai_provider():
        provider = get_ai_provider()
        if not provider.is_configured():
            raise ServiceUnavailableError(
                "AI provider is not configured. Set AI_PROVIDER=gemini, GEMINI_API_KEY, and optionally AI_MODEL in backend/.env.",
                code="AI_NOT_CONFIGURED",
            )
        return provider

    @staticmethod
    async def compare_runs(
        db: Session,
        user: User,
        payload: SimulationCompareRequest,
    ) -> SimulationCompareResponse:
        runs: List[SimulationRun] = [SimulationService.get_owned_run(db, rid, user) for rid in payload.run_ids]
        all_keys: List[str] = []
        for r in runs:
            for k in ((r.results_json or {}).get("metrics") or {}).keys():
                if k not in all_keys:
                    all_keys.append(k)

        comparison_rows: List[Dict[str, Any]] = []
        for key in all_keys:
            row: Dict[str, Any] = {"metric": key, "values": {}}
            for r in runs:
                row["values"][r.id] = ((r.results_json or {}).get("metrics") or {}).get(key)
            comparison_rows.append(row)

        ai_text: Optional[str] = None
        ai_used = False
        if payload.include_ai_summary:
            provider = SimulationService._require_ai_provider()
            compact = [
                {
                    "id": r.id,
                    "name": r.name,
                    "domain": r.domain,
                    "type": r.simulation_type,
                    "solver": r.actual_solver,
                    "status": r.status,
                    "metrics": (r.results_json or {}).get("metrics") or {},
                    "failed_conditions": (r.report_json or {}).get("failed_conditions") or [],
                }
                for r in runs
            ]
            resp = await provider.generate(
                AIRequest(
                    prompt=f"Compare these simulation runs quantitatively and recommend improvements:\n{json.dumps(compact, indent=2)}",
                    system_prompt=(
                        "You are BARBARIK AI Simulation Assistant. Compare ONLY the supplied persisted simulation runs and exact metrics. "
                        "NEVER invent solver outputs or claim tests ran that do not appear in the data."
                    ),
                    temperature=0.2,
                )
            )
            ai_text = resp.content
            ai_used = True

        return SimulationCompareResponse(
            runs=[SimulationRunOut.model_validate(r) for r in runs],
            metric_comparison=comparison_rows,
            ai_comparison=ai_text,
            ai_used=ai_used,
        )

    @staticmethod
    async def ai_recommend(
        db: Session,
        user: User,
        payload: SimulationAiRecommendRequest,
    ) -> Dict[str, Any]:
        provider = SimulationService._require_ai_provider()
        ctx = ProjectContextService.build_project_context_block(
            db=db,
            user=user,
            project_id=payload.project_id,
            query=payload.goal,
        )

        prompt = (
            f"Project Context:\n{ctx or 'None attached'}\n\n"
            f"User Simulation Goal: {payload.goal}\n"
            f"Proposed Domain/Type: {payload.proposed_domain or 'unspecified'} / {payload.proposed_simulation_type or 'unspecified'}\n"
            f"Proposed Inputs: {json.dumps(payload.proposed_inputs)}\n\n"
            "Recommend:\n1. Best BARBARIK Simulation Lab domain(s) and subtype(s) to run\n"
            "2. Missing physical/boundary/electrical parameters that must be supplied before running\n"
            "3. External solvers needed (e.g., ngspice, FreeCAD FEM/CalculiX, Gazebo/ROS 2) vs built-in SciPy models\n"
            "Do NOT invent or fabricate any simulation results."
        )
        resp = await provider.generate(
            AIRequest(
                prompt=prompt,
                system_prompt="You are BARBARIK AI Simulation Assistant. Recommend tests and identify missing parameters without fabricating solver results.",
                temperature=0.2,
            )
        )
        return {"recommendation": resp.content, "provider": resp.provider, "model": resp.model}

    @staticmethod
    async def ai_explain(
        db: Session,
        user: User,
        payload: SimulationAiExplainRequest,
    ) -> Dict[str, Any]:
        provider = SimulationService._require_ai_provider()
        run = SimulationService.get_owned_run(db, payload.run_id, user)
        ground_truth = {
            "name": run.name,
            "domain": run.domain,
            "simulation_type": run.simulation_type,
            "actual_solver": run.actual_solver,
            "execution_mode": run.execution_mode,
            "ran_real_solver": run.ran_real_solver,
            "status": run.status,
            "inputs": run.inputs_json,
            "report": run.report_json,
            "metrics": (run.results_json or {}).get("metrics") or {},
        }
        resp = await provider.generate(
            AIRequest(
                prompt=f"Question: {payload.question}\n\nPersisted Run Data:\n{json.dumps(ground_truth, indent=2)}",
                system_prompt=(
                    "You are BARBARIK AI Simulation Assistant. Analyze ONLY the supplied ground-truth simulation record. "
                    "Never invent additional solver outputs or claim external hardware certification."
                ),
                temperature=0.2,
            )
        )
        return {"explanation": resp.content, "run_id": run.id, "provider": resp.provider, "model": resp.model}
