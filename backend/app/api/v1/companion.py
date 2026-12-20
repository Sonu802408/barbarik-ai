from typing import Any, Dict

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.services.companion_service import CompanionService

router = APIRouter(prefix="/companion", tags=["Companion Growth & Relationships"])


class RelationshipCreateRequest(BaseModel):
    person_name: str = Field(min_length=1, max_length=120)
    relation_role: str = Field(min_length=1, max_length=60)
    how_to_address: str = Field(default="", max_length=120)
    respect_level: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=1000)


class LessonCreateRequest(BaseModel):
    lesson: str = Field(min_length=2, max_length=300)


@router.get("/profile", summary="Get companion developmental stage, learned lessons, and relationships")
def get_companion_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return CompanionService.get_full_state(db, current_user)


@router.post("/relationships", status_code=status.HTTP_201_CREATED, summary="Teach a family or social relationship")
def add_relationship(
    payload: RelationshipCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    rel = CompanionService.upsert_relationship(
        db=db,
        user=current_user,
        person_name=payload.person_name,
        relation_role=payload.relation_role,
        how_to_address=payload.how_to_address,
        respect_level=payload.respect_level,
        notes=payload.notes,
    )
    return {
        "id": rel.id,
        "person_name": rel.person_name,
        "relation_role": rel.relation_role,
        "how_to_address": rel.how_to_address,
        "respect_level": rel.respect_level,
        "notes": rel.notes,
    }


@router.post("/lessons", summary="Teach BARBARIK AI a personal lesson or life preference")
def add_lesson(
    payload: LessonCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    CompanionService.save_lesson(db, current_user, payload.lesson)
    return CompanionService.get_full_state(db, current_user)


@router.delete("/relationships/{rel_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a relationship entry")
def remove_relationship(
    rel_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    CompanionService.delete_relationship(db, current_user, rel_id)
