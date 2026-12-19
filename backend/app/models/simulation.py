import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, utc_now


class SimulationRun(Base):
    """Persisted engineering simulation run with inputs, logs, solver metadata, and report."""

    __tablename__ = "simulation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    cad_design_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("cad_designs.id", ondelete="SET NULL"), nullable=True
    )
    cad_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    circuit_design_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("circuit_designs.id", ondelete="SET NULL"), nullable=True
    )
    circuit_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    domain: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    simulation_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    requested_engine: Mapped[str] = mapped_column(String(80), nullable=False, default="auto")
    actual_solver: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    execution_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="built_in_solver")
    ran_real_solver: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    inputs_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    assumptions_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    results_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    report_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    logs_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    artifacts_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
