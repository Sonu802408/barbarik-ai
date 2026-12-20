from datetime import datetime
from typing import Any, List
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utc_now


class CompanionProfile(Base):
    __tablename__ = "companion_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    companion_name: Mapped[str] = mapped_column(String(120), nullable=False, default="BARBARIK AI")
    boss_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Sonu")
    maturity_stage: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    maturity_label: Mapped[str] = mapped_column(String(120), nullable=False, default="Stage 1 · Born & Curious")
    experience_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    interactions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    learned_lessons_json: Mapped[List[Any]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class UserRelationship(Base):
    __tablename__ = "user_relationships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    person_name: Mapped[str] = mapped_column(String(120), nullable=False)
    relation_role: Mapped[str] = mapped_column(String(60), nullable=False)
    how_to_address: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    respect_level: Mapped[str] = mapped_column(String(40), nullable=False, default="warm_respect")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
