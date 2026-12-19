import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, utc_now


class SupplierCatalogItem(Base):
    """Supplier & procurement record separating verified distributor quotes from indicative entries."""

    __tablename__ = "supplier_catalog_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    supplier_name: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    manufacturer: Mapped[str] = mapped_column(String(140), nullable=False, default="")
    manufacturer_part_number: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="electronics")
    unit_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    price_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    moq: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    lead_time_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    availability_status: Mapped[str] = mapped_column(String(60), nullable=False, default="unverified_check_supplier")
    datasheet_url: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    product_url: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_curated_reference: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class ManufacturingPlan(Base):
    """Persisted Manufacturing, BOM, DFM, Costing, 3D Print & Production Documentation plan."""

    __tablename__ = "manufacturing_plans"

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
    circuit_design_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("circuit_designs.id", ondelete="SET NULL"), nullable=True
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    production_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    primary_method: Mapped[str] = mapped_column(String(80), nullable=False, default="fdm_3d_printing")
    enclosure_material: Mapped[str] = mapped_column(String(80), nullable=False, default="abs")

    bom_items_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    cost_breakdown_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    dfm_report_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    print_3d_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    documentation_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
