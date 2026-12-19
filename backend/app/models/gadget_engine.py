import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, utc_now

if TYPE_CHECKING:
    from app.models.ai_brain import Conversation
    from app.models.project import Project
    from app.models.user import User


class GadgetConceptAnalysis(Base):
    """Persistent Step 3 Universal Gadget Engineering analysis, requirements, and roadmap."""

    __tablename__ = "gadget_concept_analyses"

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
    conversation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    idea_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    reference_product: Mapped[str] = mapped_column(Text, default="", nullable=False)
    attachments_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    requirements_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    domains_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    feasibility_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    breakdown_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    alternatives_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    roadmap_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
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
    conversation: Mapped["Conversation | None"] = relationship()


class EngineeringKnowledgeEntry(Base):
    """Searchable curated or user-verified engineering knowledge base entry."""

    __tablename__ = "engineering_knowledge"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True, nullable=False)
    entry_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    specs_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    applicable_domains_json: Mapped[List[str]] = mapped_column(JSONType, default=list, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(240), nullable=False)
    tags_json: Mapped[List[str]] = mapped_column(JSONType, default=list, nullable=False)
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
