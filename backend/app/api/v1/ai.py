from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.ai import (
    AIGenerateRequest,
    AIGenerateResponse,
    AIProviderConfigUpdateRequest,
    AIProviderStatusOut,
)
from app.services.ai_service import AIService

router = APIRouter(prefix="/ai", tags=["AI Provider"])


@router.get("/status", response_model=AIProviderStatusOut, summary="Inspect configured AI provider status")
def ai_status(current_user: User = Depends(get_current_user)) -> AIProviderStatusOut:
    return AIService.get_status()


@router.put(
    "/config",
    response_model=AIProviderStatusOut,
    summary="Update AI provider, model, and backend API key in backend/.env",
)
def update_ai_config(
    payload: AIProviderConfigUpdateRequest,
    current_user: User = Depends(get_current_user),
) -> AIProviderStatusOut:
    return AIService.update_config(payload)


@router.post("/generate", response_model=AIGenerateResponse, summary="Execute real LLM prompt via configured provider")
async def ai_generate(
    payload: AIGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIGenerateResponse:
    return await AIService.generate(db, current_user, payload)
