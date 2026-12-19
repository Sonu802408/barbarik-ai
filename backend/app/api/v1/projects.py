from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.project import (
    ProjectComponentCreate,
    ProjectComponentOut,
    ProjectCreate,
    ProjectDetailOut,
    ProjectHistoryOut,
    ProjectListResponse,
    ProjectUpdate,
)
from app.services.project_dashboard_service import ProjectDashboardService
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=ProjectListResponse, summary="List projects owned by current user")
def list_projects(
    category: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectListResponse:
    return ProjectService.list_projects(
        db=db,
        user=current_user,
        category=category,
        status=status_filter,
        search=search,
    )


@router.post(
    "",
    response_model=ProjectDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new gadget engineering project",
)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectDetailOut:
    return ProjectService.create_project(db, current_user, payload)


@router.get("/activity/recent", response_model=List[ProjectHistoryOut], summary="Recent activity across user projects")
def recent_activity(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[ProjectHistoryOut]:
    return ProjectService.list_recent_user_activity(db, current_user, limit=limit)


@router.get("/{project_id}", response_model=ProjectDetailOut, summary="Get project details, components, and history")
def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectDetailOut:
    return ProjectService.get_project_detail(db, project_id, current_user)


@router.patch("/{project_id}", response_model=ProjectDetailOut, summary="Update project metadata, status, or engineering slots")
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectDetailOut:
    return ProjectService.update_project(db, project_id, current_user, payload)


@router.delete("/{project_id}", response_model=MessageResponse, summary="Delete project and associated artifacts")
def delete_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    ProjectService.delete_project(db, project_id, current_user)
    return MessageResponse(message="Project deleted successfully.")


@router.get("/{project_id}/history", response_model=List[ProjectHistoryOut], summary="Get project revision history")
def get_project_history(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[ProjectHistoryOut]:
    return ProjectService.list_history(db, project_id, current_user)


@router.post(
    "/{project_id}/components",
    response_model=ProjectComponentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Attach a component specification to a project",
)
def add_project_component(
    project_id: str,
    payload: ProjectComponentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectComponentOut:
    return ProjectService.add_component(db, project_id, current_user, payload)


@router.delete(
    "/{project_id}/components/{component_id}",
    response_model=MessageResponse,
    summary="Remove a component from a project",
)
def remove_project_component(
    project_id: str,
    component_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    ProjectService.delete_component(db, project_id, component_id, current_user)
    return MessageResponse(message="Component removed from project.")


@router.get("/{project_id}/dashboard", summary="Central integrated project dashboard across all 10 modules")
def get_project_dashboard(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return ProjectDashboardService.get_project_dashboard(db, project_id, current_user)


@router.patch("/{project_id}/workflow-stage", summary="Update or skip a stage in the 12-step gadget workflow")
def update_project_workflow_stage(
    project_id: str,
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return ProjectDashboardService.update_workflow_stage(
        db=db,
        project_id=project_id,
        user=current_user,
        stage_id=str(payload.get("stage_id", "")),
        status=str(payload.get("status", "pending")),
        note=str(payload.get("note", "")),
    )


@router.post("/{project_id}/checkpoints", status_code=status.HTTP_201_CREATED, summary="Create a versioned project checkpoint")
def create_project_checkpoint(
    project_id: str,
    payload: Dict[str, Any] = Body(default={}),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return ProjectDashboardService.create_checkpoint(db, project_id, current_user, str(payload.get("label", "")))


@router.post("/{project_id}/checkpoints/{checkpoint_id}/restore", summary="Restore a saved project checkpoint")
def restore_project_checkpoint(
    project_id: str,
    checkpoint_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return ProjectDashboardService.restore_checkpoint(db, project_id, current_user, checkpoint_id)


@router.get("/{project_id}/export-bundle", summary="Export portable JSON project backup bundle (no secrets)")
def export_project_bundle(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return ProjectDashboardService.export_project_bundle(db, project_id, current_user)


@router.post("/import-bundle", status_code=status.HTTP_201_CREATED, summary="Import a portable JSON project bundle")
def import_project_bundle(
    bundle: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return ProjectDashboardService.import_project_bundle(db, current_user, bundle)
