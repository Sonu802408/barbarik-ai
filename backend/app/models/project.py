import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, utc_now

if TYPE_CHECKING:
    from app.models.file import ProjectFile
    from app.models.user import User


class Project(Base):
    """Core gadget engineering project with extensible JSON slots for future modules."""

    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="original_invention", index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="concept", index=True, nullable=False)

    # Extensible structured engineering containers for Steps 2-10
    specifications_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    architecture_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    cad_metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    electronics_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    simulation_summary_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    bom_summary_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    documentation_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)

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

    owner: Mapped["User"] = relationship(back_populates="projects")
    components: Mapped[List["ProjectComponent"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectComponent.created_at.desc()",
    )
    history: Mapped[List["ProjectHistory"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectHistory.created_at.desc()",
    )
    files: Mapped[List["ProjectFile"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectFile.created_at.desc()",
    )


class ProjectComponent(Base):
    """Extensible component entry attached to a project (BOM / subsystem component)."""

    __tablename__ = "project_components"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    part_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    subsystem: Mapped[str] = mapped_column(String(80), default="general", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    project: Mapped["Project"] = relationship(back_populates="components")


class ProjectHistory(Base):
    """Audit and engineering revision timeline for a project."""

    __tablename__ = "project_history"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    module_name: Mapped[str] = mapped_column(String(60), default="project_management", nullable=False)
    summary: Mapped[str] = mapped_column(String(280), nullable=False)
    payload_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    project: Mapped["Project"] = relationship(back_populates="history")
