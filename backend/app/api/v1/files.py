from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.file import ProjectFileListResponse, ProjectFileOut
from app.services.file_service import FileService

router = APIRouter(prefix="/projects/{project_id}/files", tags=["Project Files"])


@router.get("", response_model=ProjectFileListResponse, summary="List files attached to a project")
def list_files(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectFileListResponse:
    return FileService.list_project_files(db, project_id, current_user)


@router.post(
    "",
    response_model=ProjectFileOut,
    status_code=status.HTTP_201_CREATED,
    summary="Safely upload a CAD, PCB, 3D model, code, image, PDF, or document file",
)
async def upload_file(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectFileOut:
    return await FileService.upload_project_file(db, project_id, current_user, file)


@router.get("/{file_id}/download", summary="Download a stored project artifact safely")
def download_file(
    project_id: str,
    file_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    record, content = FileService.download_project_file(db, project_id, file_id, current_user)
    return Response(
        content=content,
        media_type=record.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{record.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{file_id}", response_model=MessageResponse, summary="Delete a stored project artifact")
def delete_file(
    project_id: str,
    file_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    FileService.delete_project_file(db, project_id, file_id, current_user)
    return MessageResponse(message="File deleted successfully.")
