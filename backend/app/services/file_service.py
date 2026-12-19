import uuid
from pathlib import Path
from typing import Tuple

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationError
from app.db.base import utc_now
from app.integrations.storage.base import ALLOWED_EXTENSIONS, classify_extension
from app.integrations.storage.local import get_storage_backend, sanitize_filename
from app.models.file import ProjectFile
from app.models.user import User
from app.schemas.file import ProjectFileListResponse, ProjectFileOut
from app.services.project_service import ProjectService


class FileService:
    @staticmethod
    async def upload_project_file(
        db: Session,
        project_id: str,
        user: User,
        upload: UploadFile,
    ) -> ProjectFileOut:
        project = ProjectService.get_owned_project(db, project_id, user)
        settings = get_settings()

        raw_name = upload.filename or ""
        safe_name = sanitize_filename(raw_name)
        ext = Path(safe_name).suffix.lower()
        category = classify_extension(safe_name)

        if not ext or category is None or ext not in ALLOWED_EXTENSIONS:
            raise ValidationError(
                f"Unsupported file extension '{ext or 'none'}'. Allowed engineering formats include CAD, PCB, 3D models, code, images, PDFs, and docs.",
                details={"allowed_extensions": sorted(ALLOWED_EXTENSIONS)},
            )

        data = await upload.read()
        if not data:
            raise ValidationError("Uploaded file is empty.")
        if len(data) > settings.max_upload_bytes:
            raise ValidationError(
                f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB."
            )

        file_id = str(uuid.uuid4())
        storage = get_storage_backend()
        stored = storage.save(
            project_id=project.id,
            category=category.value,
            file_id=file_id,
            extension=ext,
            data=data,
        )

        record = ProjectFile(
            id=file_id,
            project_id=project.id,
            uploaded_by=user.id,
            original_filename=safe_name,
            storage_key=stored.storage_key,
            storage_backend=stored.backend,
            category=category.value,
            content_type=upload.content_type or "application/octet-stream",
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            metadata_json={"extension": ext},
        )
        db.add(record)
        project.updated_at = utc_now()

        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="file_uploaded",
            module_name="file_storage",
            summary=f"Uploaded {category.value.upper()} artifact '{safe_name}' ({stored.size_bytes} bytes).",
            payload={"file_id": file_id, "category": category.value, "filename": safe_name},
        )
        db.commit()
        db.refresh(record)
        return ProjectFileOut.model_validate(record)

    @staticmethod
    def list_project_files(db: Session, project_id: str, user: User) -> ProjectFileListResponse:
        project = ProjectService.get_owned_project(db, project_id, user)
        rows = list(
            db.scalars(
                select(ProjectFile)
                .where(ProjectFile.project_id == project.id)
                .order_by(ProjectFile.created_at.desc())
            ).all()
        )
        items = [ProjectFileOut.model_validate(row) for row in rows]
        return ProjectFileListResponse(items=items, total=len(items))

    @staticmethod
    def download_project_file(
        db: Session,
        project_id: str,
        file_id: str,
        user: User,
    ) -> Tuple[ProjectFile, bytes]:
        project = ProjectService.get_owned_project(db, project_id, user)
        record = db.scalar(
            select(ProjectFile).where(
                ProjectFile.id == file_id,
                ProjectFile.project_id == project.id,
            )
        )
        if record is None:
            raise NotFoundError("ProjectFile", file_id)

        storage = get_storage_backend()
        data = storage.read(record.storage_key)
        return record, data

    @staticmethod
    def delete_project_file(
        db: Session,
        project_id: str,
        file_id: str,
        user: User,
    ) -> None:
        project = ProjectService.get_owned_project(db, project_id, user)
        record = db.scalar(
            select(ProjectFile).where(
                ProjectFile.id == file_id,
                ProjectFile.project_id == project.id,
            )
        )
        if record is None:
            raise NotFoundError("ProjectFile", file_id)

        filename = record.original_filename
        storage_key = record.storage_key
        db.delete(record)
        project.updated_at = utc_now()

        ProjectService._record_history(
            db=db,
            project_id=project.id,
            actor_id=user.id,
            event_type="file_deleted",
            module_name="file_storage",
            summary=f"Deleted artifact '{filename}'.",
        )
        db.commit()

        storage = get_storage_backend()
        storage.delete(storage_key)
