from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.base import utc_now
from app.integrations.storage.local import get_storage_backend
from app.models.file import ProjectFile
from app.models.project import Project, ProjectComponent, ProjectHistory
from app.models.user import User
from app.schemas.project import (
    ProjectComponentCreate,
    ProjectComponentOut,
    ProjectCreate,
    ProjectDetailOut,
    ProjectHistoryOut,
    ProjectListResponse,
    ProjectSummaryOut,
    ProjectUpdate,
)


class ProjectService:
    @staticmethod
    def _record_history(
        db: Session,
        project_id: str,
        actor_id: str,
        event_type: str,
        summary: str,
        module_name: str = "project_management",
        payload: Optional[dict] = None,
    ) -> ProjectHistory:
        entry = ProjectHistory(
            project_id=project_id,
            actor_id=actor_id,
            event_type=event_type,
            module_name=module_name,
            summary=summary[:280],
            payload_json=payload or {},
        )
        db.add(entry)
        return entry

    @staticmethod
    def get_owned_project(
        db: Session,
        project_id: str,
        user: User,
        with_relations: bool = False,
    ) -> Project:
        stmt = select(Project).where(Project.id == project_id)
        if with_relations:
            stmt = stmt.options(
                selectinload(Project.components),
                selectinload(Project.history),
                selectinload(Project.files),
            )
        project = db.scalar(stmt)
        if project is None:
            raise NotFoundError("Project", project_id)
        if project.owner_id != user.id:
            raise ForbiddenError("You do not have access to this project.")
        return project

    @staticmethod
    def list_projects(
        db: Session,
        user: User,
        category: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> ProjectListResponse:
        stmt = select(Project).where(Project.owner_id == user.id)
        if category:
            stmt = stmt.where(Project.category == category)
        if status:
            stmt = stmt.where(Project.status == status)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                Project.name.ilike(pattern) | Project.description.ilike(pattern)
            )

        stmt = stmt.order_by(Project.updated_at.desc())
        projects = list(db.scalars(stmt).all())

        project_ids = [p.id for p in projects]
        comp_counts: dict[str, int] = {}
        file_counts: dict[str, int] = {}

        if project_ids:
            comp_rows = db.execute(
                select(ProjectComponent.project_id, func.count(ProjectComponent.id))
                .where(ProjectComponent.project_id.in_(project_ids))
                .group_by(ProjectComponent.project_id)
            ).all()
            comp_counts = {pid: count for pid, count in comp_rows}

            file_rows = db.execute(
                select(ProjectFile.project_id, func.count(ProjectFile.id))
                .where(ProjectFile.project_id.in_(project_ids))
                .group_by(ProjectFile.project_id)
            ).all()
            file_counts = {pid: count for pid, count in file_rows}

        all_categories = sorted(
            {
                row[0]
                for row in db.execute(
                    select(Project.category).where(Project.owner_id == user.id).distinct()
                ).all()
            }
        )

        summaries: List[ProjectSummaryOut] = []
        for proj in projects:
            summaries.append(
                ProjectSummaryOut(
                    id=proj.id,
                    owner_id=proj.owner_id,
                    name=proj.name,
                    description=proj.description,
                    category=proj.category,
                    status=proj.status,
                    specifications_json=proj.specifications_json,
                    created_at=proj.created_at,
                    updated_at=proj.updated_at,
                    component_count=comp_counts.get(proj.id, 0),
                    file_count=file_counts.get(proj.id, 0),
                )
            )

        return ProjectListResponse(
            items=summaries,
            total=len(summaries),
            categories=all_categories,
        )

    @staticmethod
    def create_project(db: Session, user: User, payload: ProjectCreate) -> ProjectDetailOut:
        project = Project(
            owner_id=user.id,
            name=payload.name,
            description=payload.description.strip(),
            category=payload.category.strip(),
            status=payload.status,
            specifications_json=payload.specifications_json,
            architecture_json=payload.architecture_json,
        )
        db.add(project)
        db.flush()

        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="project_created",
            summary=f"Created project '{project.name}' ({project.category}).",
            payload={"status": project.status, "category": project.category},
        )
        db.commit()
        return ProjectService.get_project_detail(db, project.id, user)

    @staticmethod
    def get_project_detail(db: Session, project_id: str, user: User) -> ProjectDetailOut:
        project = ProjectService.get_owned_project(db, project_id, user, with_relations=True)
        return ProjectDetailOut(
            id=project.id,
            owner_id=project.owner_id,
            name=project.name,
            description=project.description,
            category=project.category,
            status=project.status,
            specifications_json=project.specifications_json,
            architecture_json=project.architecture_json,
            cad_metadata_json=project.cad_metadata_json,
            electronics_json=project.electronics_json,
            simulation_summary_json=project.simulation_summary_json,
            bom_summary_json=project.bom_summary_json,
            documentation_json=project.documentation_json,
            created_at=project.created_at,
            updated_at=project.updated_at,
            components=[ProjectComponentOut.model_validate(c) for c in project.components],
            history=[ProjectHistoryOut.model_validate(h) for h in project.history],
            file_count=len(project.files),
        )

    @staticmethod
    def update_project(
        db: Session,
        project_id: str,
        user: User,
        payload: ProjectUpdate,
    ) -> ProjectDetailOut:
        project = ProjectService.get_owned_project(db, project_id, user)
        changes: dict[str, dict] = {}
        update_data = payload.model_dump(exclude_unset=True)

        for field, new_value in update_data.items():
            old_value = getattr(project, field)
            if isinstance(new_value, str):
                new_value = new_value.strip()
            if old_value != new_value:
                setattr(project, field, new_value)
                changes[field] = {"from": old_value, "to": new_value}

        if changes:
            project.updated_at = utc_now()
            summary = f"Updated {', '.join(changes.keys())}."
            if "status" in changes:
                summary = (
                    f"Status transitioned from '{changes['status']['from']}' "
                    f"to '{changes['status']['to']}'."
                )
            ProjectService._record_history(
                db=db,
                project_id=project.id,
                actor_id=user.id,
                event_type="project_updated",
                summary=summary,
                payload={"fields": list(changes.keys())},
            )
            db.commit()

        return ProjectService.get_project_detail(db, project.id, user)

    @staticmethod
    def delete_project(db: Session, project_id: str, user: User) -> None:
        project = ProjectService.get_owned_project(db, project_id, user, with_relations=True)
        storage = get_storage_backend()
        for file_record in project.files:
            storage.delete(file_record.storage_key)

        db.delete(project)
        db.commit()

    @staticmethod
    def add_component(
        db: Session,
        project_id: str,
        user: User,
        payload: ProjectComponentCreate,
    ) -> ProjectComponentOut:
        project = ProjectService.get_owned_project(db, project_id, user)
        component = ProjectComponent(
            project_id=project.id,
            name=payload.name.strip(),
            part_number=payload.part_number.strip() if payload.part_number else None,
            subsystem=payload.subsystem.strip(),
            quantity=payload.quantity,
            notes=payload.notes.strip(),
            metadata_json=payload.metadata_json,
        )
        db.add(component)
        project.updated_at = utc_now()
        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="component_added",
            module_name="universal_gadget_engine",
            summary=f"Added component '{component.name}' (x{component.quantity}) to {component.subsystem}.",
            payload={"component_name": component.name, "subsystem": component.subsystem},
        )
        db.commit()
        db.refresh(component)
        return ProjectComponentOut.model_validate(component)

    @staticmethod
    def delete_component(
        db: Session,
        project_id: str,
        component_id: str,
        user: User,
    ) -> None:
        project = ProjectService.get_owned_project(db, project_id, user)
        component = db.scalar(
            select(ProjectComponent).where(
                ProjectComponent.id == component_id,
                ProjectComponent.project_id == project.id,
            )
        )
        if component is None:
            raise NotFoundError("ProjectComponent", component_id)

        comp_name = component.name
        db.delete(component)
        project.updated_at = utc_now()
        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="component_removed",
            module_name="universal_gadget_engine",
            summary=f"Removed component '{comp_name}'.",
        )
        db.commit()

    @staticmethod
    def list_history(
        db: Session,
        project_id: str,
        user: User,
    ) -> List[ProjectHistoryOut]:
        project = ProjectService.get_owned_project(db, project_id, user)
        rows = list(
            db.scalars(
                select(ProjectHistory)
                .where(ProjectHistory.project_id == project.id)
                .order_by(ProjectHistory.created_at.desc())
                .limit(100)
            ).all()
        )
        return [ProjectHistoryOut.model_validate(r) for r in rows]

    @staticmethod
    def list_recent_user_activity(db: Session, user: User, limit: int = 20) -> List[ProjectHistoryOut]:
        rows = list(
            db.scalars(
                select(ProjectHistory)
                .join(Project, Project.id == ProjectHistory.project_id)
                .where(Project.owner_id == user.id)
                .order_by(ProjectHistory.created_at.desc())
                .limit(limit)
            ).all()
        )
        return [ProjectHistoryOut.model_validate(r) for r in rows]
