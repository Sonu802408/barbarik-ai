import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging import get_recent_system_errors
from app.db.base import utc_now
from app.db.session import check_database_connection
from app.integrations.ai.registry import get_ai_provider
from app.models.agents import AgentApprovalRequest, AgentTask, AgentWorkflowRun
from app.models.ai_brain import ProjectMemory
from app.models.cad_design import CadDesign
from app.models.electronics import CircuitDesign
from app.models.file import ProjectFile
from app.models.firmware import FirmwareProject
from app.models.gadget_engine import GadgetConceptAnalysis
from app.models.manufacturing import ManufacturingPlan
from app.models.project import Project, ProjectComponent
from app.models.simulation import SimulationRun
from app.models.user import User
from app.services.project_service import ProjectService

WORKFLOW_STAGE_DEFS = [
    {"id": "idea_brief", "order": 1, "title": "Describe Gadget Idea", "module": "projects"},
    {"id": "ai_understanding", "order": 2, "title": "AI Understanding & Brief", "module": "ai_brain"},
    {"id": "clarifying_questions", "order": 3, "title": "Clarifying Requirement Questions", "module": "universal_gadget_engine"},
    {"id": "engineering_plan", "order": 4, "title": "Universal Engineering Plan", "module": "universal_gadget_engine"},
    {"id": "mechanical_cad", "order": 5, "title": "Mechanical & 3D CAD Design", "module": "cad_engineering"},
    {"id": "electronics_arch", "order": 6, "title": "Electronics Architecture", "module": "electronics_circuit"},
    {"id": "pcb_workflow", "order": 7, "title": "PCB Layout & DRC", "module": "pcb_engineering"},
    {"id": "simulation_plan", "order": 8, "title": "Simulation & Physics Solvers", "module": "simulation_testing"},
    {"id": "firmware_software", "order": 9, "title": "Firmware & Companion Software", "module": "firmware_embedded"},
    {"id": "manufacturing_bom", "order": 10, "title": "Manufacturing, BOM & Costing", "module": "manufacturing_cost"},
    {"id": "multi_agent_review", "order": 11, "title": "Multi-Agent AI Review", "module": "ai_engineering_agents"},
    {"id": "final_approval", "order": 12, "title": "Final User Approval & Release", "module": "documentation_reporting"},
]


class ProjectDashboardService:
    """Step 10 central project integration, 12-stage workflow, checkpoints, backup & monitoring."""

    @staticmethod
    def get_project_dashboard(db: Session, project_id: str, user: User) -> Dict[str, Any]:
        project = ProjectService.get_owned_project(db, project_id, user, with_relations=True)

        analyses = list(
            db.scalars(
                select(GadgetConceptAnalysis)
                .where(GadgetConceptAnalysis.user_id == user.id, GadgetConceptAnalysis.project_id == project.id)
                .order_by(GadgetConceptAnalysis.updated_at.desc())
            ).all()
        )
        cads = list(
            db.scalars(
                select(CadDesign)
                .where(CadDesign.user_id == user.id, CadDesign.project_id == project.id)
                .order_by(CadDesign.updated_at.desc())
            ).all()
        )
        circuits = list(
            db.scalars(
                select(CircuitDesign)
                .where(CircuitDesign.user_id == user.id, CircuitDesign.project_id == project.id)
                .order_by(CircuitDesign.updated_at.desc())
            ).all()
        )
        sims = list(
            db.scalars(
                select(SimulationRun)
                .where(SimulationRun.user_id == user.id, SimulationRun.project_id == project.id)
                .order_by(SimulationRun.created_at.desc())
            ).all()
        )
        fws = list(
            db.scalars(
                select(FirmwareProject)
                .where(FirmwareProject.user_id == user.id, FirmwareProject.project_id == project.id)
                .order_by(FirmwareProject.updated_at.desc())
            ).all()
        )
        mfgs = list(
            db.scalars(
                select(ManufacturingPlan)
                .where(ManufacturingPlan.user_id == user.id, ManufacturingPlan.project_id == project.id)
                .order_by(ManufacturingPlan.updated_at.desc())
            ).all()
        )
        agent_runs = list(
            db.scalars(
                select(AgentWorkflowRun)
                .where(AgentWorkflowRun.user_id == user.id, AgentWorkflowRun.project_id == project.id)
                .order_by(AgentWorkflowRun.created_at.desc())
            ).all()
        )
        pending_approvals = list(
            db.scalars(
                select(AgentApprovalRequest)
                .where(
                    AgentApprovalRequest.user_id == user.id,
                    AgentApprovalRequest.project_id == project.id,
                    AgentApprovalRequest.status == "pending",
                )
                .order_by(AgentApprovalRequest.created_at.desc())
            ).all()
        )
        memories_count = len(
            list(
                db.scalars(
                    select(ProjectMemory.id).where(
                        ProjectMemory.user_id == user.id, ProjectMemory.project_id == project.id
                    )
                ).all()
            )
        )

        # Compute live 12-stage workflow status with user skip/override support
        overrides = (project.specifications_json or {}).get("workflow_overrides") or {}
        has_pcb_layout = any(bool((c.pcb_json or {}).get("footprints") or (c.pcb_json or {}).get("board_outline_mm")) for c in circuits)
        has_approved_run = any(r.status == "completed" for r in agent_runs)

        auto_status_map = {
            "idea_brief": "completed" if len(project.description.strip()) >= 5 else "in_progress",
            "ai_understanding": "completed" if (memories_count > 0 or len(analyses) > 0) else "pending",
            "clarifying_questions": "completed" if len(analyses) > 0 else "pending",
            "engineering_plan": "completed" if (len(analyses) > 0 or bool(project.architecture_json)) else "pending",
            "mechanical_cad": "completed" if len(cads) > 0 else "pending",
            "electronics_arch": "completed" if len(circuits) > 0 else "pending",
            "pcb_workflow": "completed" if has_pcb_layout else "pending",
            "simulation_plan": "completed" if any(s.status == "completed" for s in sims) else ("in_progress" if len(sims) > 0 else "pending"),
            "firmware_software": "completed" if any((fw.build_logs_json or {}).get("build_status") != "failed" for fw in fws) and len(fws) > 0 else ("in_progress" if len(fws) > 0 else "pending"),
            "manufacturing_bom": "completed" if len(mfgs) > 0 else "pending",
            "multi_agent_review": "completed" if len(agent_runs) > 0 else "pending",
            "final_approval": "completed" if has_approved_run and len(pending_approvals) == 0 else ("in_progress" if len(agent_runs) > 0 else "pending"),
        }

        stages: List[Dict[str, Any]] = []
        for sdef in WORKFLOW_STAGE_DEFS:
            sid = sdef["id"]
            ovr = overrides.get(sid) or {}
            st = ovr.get("status") if ovr.get("status") in ("completed", "skipped", "in_progress", "pending") else auto_status_map[sid]
            stages.append({**sdef, "status": st, "note": ovr.get("note", "")})

        done_or_skipped = sum(1 for s in stages if s["status"] in ("completed", "skipped"))
        completion_pct = round((done_or_skipped / len(stages)) * 100.0, 1)
        current_stage = next((s for s in stages if s["status"] in ("in_progress", "pending")), stages[-1])

        checkpoints = list((project.specifications_json or {}).get("checkpoints") or [])
        latest_mfg = mfgs[0] if mfgs else None

        dossier_md = "\n".join([
            f"# BARBARIK AI Engineering Dossier: {project.name}",
            f"- **Category**: `{project.category}` | **Lifecycle Status**: `{project.status}` | **Workflow Progress**: {completion_pct}%",
            f"- **Description**: {project.description or 'None'}",
            "",
            "## Module Integration Summary",
            f"- **Concept Analyses**: {len(analyses)} | **Project Memories**: {memories_count}",
            f"- **3D CAD Designs**: {len(cads)} ({', '.join(c.name for c in cads[:3]) or 'None'})",
            f"- **Circuits / PCB**: {len(circuits)} ({', '.join(c.name for c in circuits[:3]) or 'None'})",
            f"- **Simulations**: {len(sims)} ({sum(1 for s in sims if s.status == 'completed')} completed)",
            f"- **Firmware Projects**: {len(fws)} ({', '.join(f'{fw.name} [{fw.board_id}]' for fw in fws[:3]) or 'None'})",
            f"- **Manufacturing & BOM Plans**: {len(mfgs)} (Latest Est. Total: {latest_mfg.cost_breakdown_json.get('total_estimated_cost', 'N/A') if latest_mfg else 'N/A'} {latest_mfg.currency if latest_mfg else ''})",
            f"- **Multi-Agent Reviews**: {len(agent_runs)} | **Pending Approvals**: {len(pending_approvals)}",
            f"- **Stored Vault Artifacts**: {len(project.files)} | **Saved Checkpoints**: {len(checkpoints)}",
        ])

        return {
            "project_id": project.id,
            "name": project.name,
            "description": project.description,
            "category": project.category,
            "status": project.status,
            "current_stage": current_stage,
            "completion_pct": completion_pct,
            "workflow_stages": stages,
            "requirements": project.specifications_json or {},
            "summary_counts": {
                "analyses": len(analyses),
                "cad_designs": len(cads),
                "circuits": len(circuits),
                "simulations": len(sims),
                "firmware_projects": len(fws),
                "manufacturing_plans": len(mfgs),
                "agent_runs": len(agent_runs),
                "pending_approvals": len(pending_approvals),
                "memories": memories_count,
                "files": len(project.files),
                "components": len(project.components),
                "checkpoints": len(checkpoints),
            },
            "modules": {
                "cad_designs": [{"id": c.id, "name": c.name, "version": c.version} for c in cads[:6]],
                "circuits": [{"id": c.id, "name": c.name, "version": c.version, "erc": (c.erc_drc_json or {}).get("status")} for c in circuits[:6]],
                "simulations": [{"id": s.id, "name": s.name, "domain": s.domain, "status": s.status} for s in sims[:6]],
                "firmware_projects": [{"id": f.id, "name": f.name, "board_id": f.board_id, "build_status": (f.build_logs_json or {}).get("build_status")} for f in fws[:6]],
                "manufacturing_plans": [{"id": m.id, "name": m.name, "currency": m.currency, "qty": m.production_quantity, "total_cost": (m.cost_breakdown_json or {}).get("total_estimated_cost")} for m in mfgs[:6]],
                "agent_runs": [{"id": r.id, "archetype": r.archetype, "status": r.status, "conflicts": len(r.conflicts_json or [])} for r in agent_runs[:6]],
                "pending_approvals": [{"id": a.id, "run_id": a.run_id, "title": a.title, "action_type": a.action_type} for a in pending_approvals],
            },
            "checkpoints": checkpoints,
            "documentation_dossier_md": dossier_md,
        }

    @staticmethod
    def update_workflow_stage(
        db: Session,
        project_id: str,
        user: User,
        stage_id: str,
        status: str,
        note: str = "",
    ) -> Dict[str, Any]:
        valid_ids = {s["id"] for s in WORKFLOW_STAGE_DEFS}
        if stage_id not in valid_ids:
            raise ValidationError(f"Unknown workflow stage '{stage_id}'.")
        if status not in ("completed", "skipped", "in_progress", "pending"):
            raise ValidationError("Invalid workflow stage status.")
        project = ProjectService.get_owned_project(db, project_id, user)
        specs = dict(project.specifications_json or {})
        overrides = dict(specs.get("workflow_overrides") or {})
        overrides[stage_id] = {"status": status, "note": note.strip(), "updated_at": utc_now().isoformat()}
        specs["workflow_overrides"] = overrides
        project.specifications_json = specs
        project.updated_at = utc_now()
        ProjectService._record_history(
            db, project.id, user.id, "workflow_stage_updated",
            f"Workflow stage '{stage_id}' marked '{status}'.", module_name="documentation_reporting",
        )
        db.commit()
        return ProjectDashboardService.get_project_dashboard(db, project.id, user)

    @staticmethod
    def create_checkpoint(db: Session, project_id: str, user: User, label: str) -> Dict[str, Any]:
        project = ProjectService.get_owned_project(db, project_id, user, with_relations=True)
        specs = dict(project.specifications_json or {})
        checkpoints = list(specs.get("checkpoints") or [])
        snapshot = {
            "name": project.name,
            "description": project.description,
            "category": project.category,
            "status": project.status,
            "architecture_json": project.architecture_json,
            "cad_metadata_json": project.cad_metadata_json,
            "electronics_json": project.electronics_json,
            "simulation_summary_json": project.simulation_summary_json,
            "bom_summary_json": project.bom_summary_json,
            "documentation_json": project.documentation_json,
            "component_count": len(project.components),
        }
        digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        cp = {
            "id": str(uuid.uuid4())[:8],
            "label": label.strip() or f"Checkpoint v{len(checkpoints) + 1}",
            "created_at": utc_now().isoformat(),
            "sha256": digest,
            "snapshot": snapshot,
        }
        checkpoints.insert(0, cp)
        specs["checkpoints"] = checkpoints[:25]
        project.specifications_json = specs
        project.updated_at = utc_now()
        ProjectService._record_history(
            db, project.id, user.id, "checkpoint_created",
            f"Saved project checkpoint '{cp['label']}' ({digest[:10]}).", module_name="project_management",
        )
        db.commit()
        return cp

    @staticmethod
    def restore_checkpoint(db: Session, project_id: str, user: User, checkpoint_id: str) -> Dict[str, Any]:
        project = ProjectService.get_owned_project(db, project_id, user)
        specs = dict(project.specifications_json or {})
        checkpoints = list(specs.get("checkpoints") or [])
        cp = next((c for c in checkpoints if c.get("id") == checkpoint_id), None)
        if not cp:
            raise NotFoundError("ProjectCheckpoint", checkpoint_id)
        snap = cp["snapshot"]
        project.name = snap.get("name", project.name)
        project.description = snap.get("description", project.description)
        project.category = snap.get("category", project.category)
        project.status = snap.get("status", project.status)
        project.architecture_json = snap.get("architecture_json", {})
        project.cad_metadata_json = snap.get("cad_metadata_json", {})
        project.electronics_json = snap.get("electronics_json", {})
        project.simulation_summary_json = snap.get("simulation_summary_json", {})
        project.bom_summary_json = snap.get("bom_summary_json", {})
        project.documentation_json = snap.get("documentation_json", {})
        project.updated_at = utc_now()
        ProjectService._record_history(
            db, project.id, user.id, "checkpoint_restored",
            f"Restored project checkpoint '{cp['label']}'.", module_name="project_management",
        )
        db.commit()
        return ProjectDashboardService.get_project_dashboard(db, project.id, user)

    @staticmethod
    def export_project_bundle(db: Session, project_id: str, user: User) -> Dict[str, Any]:
        project = ProjectService.get_owned_project(db, project_id, user, with_relations=True)
        dashboard = ProjectDashboardService.get_project_dashboard(db, project.id, user)
        memories = list(
            db.scalars(
                select(ProjectMemory).where(ProjectMemory.user_id == user.id, ProjectMemory.project_id == project.id)
            ).all()
        )
        return {
            "barbarik_bundle_version": "1.0",
            "exported_at": utc_now().isoformat(),
            "project": {
                "name": project.name,
                "description": project.description,
                "category": project.category,
                "status": project.status,
                "specifications_json": project.specifications_json,
                "architecture_json": project.architecture_json,
                "cad_metadata_json": project.cad_metadata_json,
                "electronics_json": project.electronics_json,
                "simulation_summary_json": project.simulation_summary_json,
                "bom_summary_json": project.bom_summary_json,
                "documentation_json": project.documentation_json,
            },
            "components": [
                {"name": c.name, "part_number": c.part_number, "subsystem": c.subsystem, "quantity": c.quantity, "notes": c.notes}
                for c in project.components
            ],
            "memories": [
                {"memory_type": m.memory_type, "title": m.title, "content": m.content, "importance": m.importance, "tags": m.tags_json}
                for m in memories
            ],
            "dashboard_summary": dashboard["summary_counts"],
        }

    @staticmethod
    def import_project_bundle(db: Session, user: User, bundle: Dict[str, Any]) -> Dict[str, Any]:
        proj_data = bundle.get("project")
        if not isinstance(proj_data, dict) or not proj_data.get("name"):
            raise ValidationError("Invalid project export bundle: missing 'project.name'.")
        new_proj = Project(
            owner_id=user.id,
            name=f"{str(proj_data['name']).strip()} (Imported)"[:160],
            description=str(proj_data.get("description") or ""),
            category=str(proj_data.get("category") or "original_invention"),
            status=str(proj_data.get("status") or "concept"),
            specifications_json=proj_data.get("specifications_json") or {},
            architecture_json=proj_data.get("architecture_json") or {},
            cad_metadata_json=proj_data.get("cad_metadata_json") or {},
            electronics_json=proj_data.get("electronics_json") or {},
            simulation_summary_json=proj_data.get("simulation_summary_json") or {},
            bom_summary_json=proj_data.get("bom_summary_json") or {},
            documentation_json=proj_data.get("documentation_json") or {},
        )
        db.add(new_proj)
        db.flush()
        for c in (bundle.get("components") or [])[:200]:
            db.add(
                ProjectComponent(
                    project_id=new_proj.id,
                    name=str(c.get("name") or "Component")[:160],
                    part_number=c.get("part_number"),
                    subsystem=str(c.get("subsystem") or "general")[:80],
                    quantity=max(1, int(c.get("quantity") or 1)),
                    notes=str(c.get("notes") or ""),
                )
            )
        ProjectService._record_history(
            db, new_proj.id, user.id, "project_imported",
            f"Imported project bundle '{new_proj.name}'.", module_name="project_management",
        )
        db.commit()
        return ProjectDashboardService.get_project_dashboard(db, new_proj.id, user)

    @staticmethod
    def get_system_monitoring(db: Session, user: User) -> Dict[str, Any]:
        settings = get_settings()
        db_ok, db_dialect, db_msg = check_database_connection(db)
        ai = get_ai_provider(settings)

        failed_sims = list(
            db.scalars(
                select(SimulationRun).where(SimulationRun.user_id == user.id, SimulationRun.status == "failed").limit(20)
            ).all()
        )
        failed_tasks = list(
            db.scalars(
                select(AgentTask).where(AgentTask.user_id == user.id, AgentTask.status == "failed").limit(20)
            ).all()
        )
        user_files = list(
            db.scalars(
                select(ProjectFile).where(ProjectFile.uploaded_by == user.id)
            ).all()
        )
        total_storage_bytes = sum(f.size_bytes for f in user_files)

        return {
            "service_health": {
                "status": "healthy" if db_ok else "degraded",
                "database_connected": db_ok,
                "database_dialect": db_dialect,
                "database_message": db_msg,
                "ai_provider": ai.provider_name,
                "ai_configured": ai.is_configured(),
                "storage_backend": settings.STORAGE_BACKEND,
                "user_storage_bytes": total_storage_bytes,
                "user_file_count": len(user_files),
            },
            "recent_api_errors": get_recent_system_errors(30),
            "failed_simulations": [
                {"id": s.id, "name": s.name, "domain": s.domain, "error": s.error_message} for s in failed_sims
            ],
            "failed_agent_tasks": [
                {"id": t.id, "agent_id": t.agent_id, "title": t.title, "error": t.error_message} for t in failed_tasks
            ],
        }

    @staticmethod
    def export_user_backup(db: Session, user: User) -> Dict[str, Any]:
        projects = list(db.scalars(select(Project).where(Project.owner_id == user.id)).all())
        bundles = [ProjectDashboardService.export_project_bundle(db, p.id, user) for p in projects]
        return {
            "barbarik_user_backup_version": "1.0",
            "user_email": user.email,
            "exported_at": utc_now().isoformat(),
            "project_count": len(bundles),
            "projects": bundles,
        }

    @staticmethod
    def cleanup_orphaned_storage(db: Session, user: User) -> Dict[str, Any]:
        settings = get_settings()
        if settings.STORAGE_BACKEND != "local":
            return {"cleaned_files": 0, "reclaimed_bytes": 0, "note": "Remote storage cleanup not applicable."}
        root = Path(settings.STORAGE_LOCAL_ROOT) / "projects"
        if not root.exists():
            return {"cleaned_files": 0, "reclaimed_bytes": 0}
        user_projects = list(db.scalars(select(Project.id).where(Project.owner_id == user.id)).all())
        known_keys = set(
            db.scalars(select(ProjectFile.storage_key).where(ProjectFile.project_id.in_(user_projects))).all()
        ) if user_projects else set()

        cleaned = 0
        reclaimed = 0
        for pid in user_projects:
            pdir = root / pid
            if not pdir.exists():
                continue
            for fpath in pdir.rglob("*"):
                if fpath.is_file():
                    rel_key = fpath.relative_to(Path(settings.STORAGE_LOCAL_ROOT)).as_posix()
                    if rel_key not in known_keys:
                        sz = fpath.stat().st_size
                        fpath.unlink(missing_ok=True)
                        cleaned += 1
                        reclaimed += sz
        return {"cleaned_files": cleaned, "reclaimed_bytes": reclaimed}
