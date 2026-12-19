import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, utc_now

if TYPE_CHECKING:
    from app.models.file import ProjectFile
    from app.models.project import Project
    from app.models.user import User


class ElectronicComponent(Base):
    """Searchable curated & user-verified electronic component entry across 20 categories."""

    __tablename__ = "electronic_components"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    part_number: Mapped[str] = mapped_column(String(120), index=True, default="", nullable=False)
    package: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    footprint: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    symbol_type: Mapped[str] = mapped_column(String(60), default="ic", nullable=False)
    datasheet_url: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    source_reference: Mapped[str] = mapped_column(String(240), nullable=False)
    ratings_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    pins_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    is_curated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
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


class CircuitDesign(Base):
    """Persistent schematic, wiring, ERC/DRC, power safety, and PCB layout workspace."""

    __tablename__ = "circuit_designs"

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
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    schematic_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    pcb_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    erc_drc_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    power_safety_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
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


class DatasheetDocument(Base):
    """Uploaded component datasheet PDF with page-indexed text & extracted specifications."""

    __tablename__ = "datasheet_documents"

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
    project_file_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("project_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    component_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("electronic_components.id", ondelete="SET NULL"),
        nullable=True,
    )
    filename: Mapped[str] = mapped_column(String(240), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extracted_specs_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    pages_text_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    user: Mapped["User"] = relationship()
    project: Mapped["Project | None"] = relationship()
    project_file: Mapped["ProjectFile | None"] = relationship()
