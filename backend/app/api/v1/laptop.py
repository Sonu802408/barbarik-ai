from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.models.user import User
from app.services.laptop_control_service import LaptopControlService

router = APIRouter(prefix="/laptop", tags=["Laptop Control"])


class LaptopCommandRequest(BaseModel):
    action: str = Field(min_length=1, max_length=60)
    params: Dict[str, Any] = Field(default_factory=dict)


@router.get("/status", summary="Inspect host laptop status or bridge requirement")
def laptop_status(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return LaptopControlService.execute("system_info")


@router.post("/execute", summary="Execute a safe laptop inspection, settings, or app action")
def laptop_execute(
    payload: LaptopCommandRequest,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return LaptopControlService.execute(payload.action, payload.params)
