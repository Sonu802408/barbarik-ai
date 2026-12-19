from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.module import ModuleRegistryResponse
from app.services.module_service import ModuleService

router = APIRouter(prefix="/modules", tags=["Engineering Modules"])


@router.get("", response_model=ModuleRegistryResponse, summary="List BARBARIK AI modules and integration contracts")
def list_modules(current_user: User = Depends(get_current_user)) -> ModuleRegistryResponse:
    return ModuleService.get_registry()
