from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.memory import (
    MemoryExtractRequest,
    MemoryExtractResponse,
    ProjectMemoryCreate,
    ProjectMemoryListResponse,
    ProjectMemoryOut,
    ProjectMemoryUpdate,
)
from app.services.memory_service import MemoryService

router = APIRouter(prefix="/projects/{project_id}/memories", tags=["Project Memory"])


@router.get(
    "",
    response_model=ProjectMemoryListResponse,
    summary="List or search long-term engineering memories for a project",
)
def list_memories(
    project_id: str,
    memory_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectMemoryListResponse:
    return MemoryService.list_memories(
        db=db,
        user=current_user,
        project_id=project_id,
        memory_type=memory_type,
        search=search,
    )


@router.post(
    "",
    response_model=ProjectMemoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Save a durable decision, requirement, constraint, or insight to project memory",
)
def create_memory(
    project_id: str,
    payload: ProjectMemoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectMemoryOut:
    return MemoryService.create_memory(db, current_user, project_id, payload)


@router.post(
    "/extract",
    response_model=MemoryExtractResponse,
    summary="Use the configured AI Brain to distill durable memories from a discussion",
)
async def extract_memories(
    project_id: str,
    payload: MemoryExtractRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MemoryExtractResponse:
    return await MemoryService.extract_and_save_insights(db, current_user, project_id, payload)


@router.patch(
    "/{memory_id}",
    response_model=ProjectMemoryOut,
    summary="Update a saved project memory entry",
)
def update_memory(
    project_id: str,
    memory_id: str,
    payload: ProjectMemoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectMemoryOut:
    return MemoryService.update_memory(db, current_user, project_id, memory_id, payload)


@router.delete(
    "/{memory_id}",
    response_model=MessageResponse,
    summary="Delete a project memory entry",
)
def delete_memory(
    project_id: str,
    memory_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    MemoryService.delete_memory(db, current_user, project_id, memory_id)
    return MessageResponse(message="Project memory deleted successfully.")
