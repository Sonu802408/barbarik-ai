import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, utc_now

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.user import User


class CadDesign(Base):
    """Persistent editable Step 4 3D/CAD assembly design scoped by user and optional project."""

    __tablename__ = "cad_designs"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    parent_design_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    unit: Mapped[str] = mapped_column(String(12), default="mm", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    scene_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    analysis_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    generation_meta_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    user: Mapped["User"] = relationship()
    project: Mapped["Project | None"] = relationship()
    versions: Mapped[List["CadDesignVersion"]] = relationship(
        back_populates="design",
        cascade="all, delete-orphan",
        order_by="CadDesignVersion.version_number.desc()",
    )


class CadDesignVersion(Base):
    """Immutable version snapshot for a CadDesign."""

    __tablename__ = "cad_design_versions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    design_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("cad_designs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    commit_note: Mapped[str] = mapped_column(String(280), default="Saved snapshot", nullable=False)
    scene_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    analysis_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    design: Mapped["CadDesign"] = relationship(back_populates="versions")
