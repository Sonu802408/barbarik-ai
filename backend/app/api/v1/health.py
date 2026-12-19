from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.base import utc_now
from app.db.session import check_database_connection, get_db
from app.integrations.ai.registry import get_ai_provider
from app.models.user import User
from app.schemas.common import HealthResponse
from app.services.project_dashboard_service import ProjectDashboardService

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="System and database health check")
def health_check(response: Response, db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    db_ok, db_dialect, db_message = check_database_connection(db)
    ai_provider = get_ai_provider(settings)

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="healthy" if db_ok else "degraded",
        app_name=settings.APP_NAME,
        tagline=settings.APP_TAGLINE,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        database_connected=db_ok,
        database_dialect=db_dialect,
        database_message=db_message,
        storage_backend=settings.STORAGE_BACKEND,
        ai_provider=ai_provider.provider_name,
        ai_configured=ai_provider.is_configured(),
        timestamp=utc_now(),
    )


@router.get("/system/monitoring", summary="Centralized error monitoring, task failure tracking & service diagnostics")
def system_monitoring(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return ProjectDashboardService.get_system_monitoring(db, current_user)


@router.get("/system/backup", summary="Export user-scoped backup of all owned projects")
def system_user_backup(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return ProjectDashboardService.export_user_backup(db, current_user)


@router.post("/system/storage-cleanup", summary="Remove orphaned unreferenced local artifacts for current user")
def system_storage_cleanup(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return ProjectDashboardService.cleanup_orphaned_storage(db, current_user)
