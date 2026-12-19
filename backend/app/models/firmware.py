import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, utc_now


class FirmwareProject(Base):
    """Persisted embedded firmware workspace linked to hardware projects and schematics."""

    __tablename__ = "firmware_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    circuit_design_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("circuit_designs.id", ondelete="SET NULL"), nullable=True
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    board_id: Mapped[str] = mapped_column(String(80), nullable=False, default="esp32_devkit")
    framework: Mapped[str] = mapped_column(String(60), nullable=False, default="arduino")
    version: Mapped[str] = mapped_column(String(40), nullable=False, default="0.1.0")
    port_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")

    files_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    settings_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    build_logs_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    comm_config_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    companion_app_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    tinyml_config_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    ota_manifest_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class FirmwareRelease(Base):
    """Versioned firmware release and signed OTA verification manifest."""

    __tablename__ = "firmware_releases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    firmware_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("firmware_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    changelog: Mapped[str] = mapped_column(Text, nullable=False, default="")
    build_status: Mapped[str] = mapped_column(String(40), nullable=False, default="validated")
    target_binary_produced: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    hmac_signature: Mapped[str] = mapped_column(String(128), nullable=False)
    estimated_flash_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_ram_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    manifest_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
