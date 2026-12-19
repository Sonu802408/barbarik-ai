"""Add Step 8 Manufacturing, BOM & Product Costing Studio tables.

Revision ID: 20261201_0008
Revises: 20261201_0007
Create Date: 2026-12-01 14:52:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0008"
down_revision: Union[str, Sequence[str], None] = "20261201_0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "supplier_catalog_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("supplier_name", sa.String(length=140), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("manufacturer", sa.String(length=140), nullable=False),
        sa.Column("manufacturer_part_number", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("price_verified", sa.Boolean(), nullable=False),
        sa.Column("moq", sa.Integer(), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column("availability_status", sa.String(length=60), nullable=False),
        sa.Column("datasheet_url", sa.String(length=400), nullable=False),
        sa.Column("product_url", sa.String(length=400), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_curated_reference", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_supplier_catalog_items_manufacturer_part_number"), "supplier_catalog_items", ["manufacturer_part_number"], unique=False)
    op.create_index(op.f("ix_supplier_catalog_items_product_name"), "supplier_catalog_items", ["product_name"], unique=False)
    op.create_index(op.f("ix_supplier_catalog_items_supplier_name"), "supplier_catalog_items", ["supplier_name"], unique=False)
    op.create_index(op.f("ix_supplier_catalog_items_user_id"), "supplier_catalog_items", ["user_id"], unique=False)

    op.create_table(
        "manufacturing_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("cad_design_id", sa.String(length=36), nullable=True),
        sa.Column("circuit_design_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("production_quantity", sa.Integer(), nullable=False),
        sa.Column("primary_method", sa.String(length=80), nullable=False),
        sa.Column("enclosure_material", sa.String(length=80), nullable=False),
        sa.Column("bom_items_json", json_type, nullable=False),
        sa.Column("cost_breakdown_json", json_type, nullable=False),
        sa.Column("dfm_report_json", json_type, nullable=False),
        sa.Column("print_3d_json", json_type, nullable=False),
        sa.Column("documentation_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["cad_design_id"], ["cad_designs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["circuit_design_id"], ["circuit_designs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_manufacturing_plans_project_id"), "manufacturing_plans", ["project_id"], unique=False)
    op.create_index(op.f("ix_manufacturing_plans_user_id"), "manufacturing_plans", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_manufacturing_plans_user_id"), table_name="manufacturing_plans")
    op.drop_index(op.f("ix_manufacturing_plans_project_id"), table_name="manufacturing_plans")
    op.drop_table("manufacturing_plans")
    op.drop_index(op.f("ix_supplier_catalog_items_user_id"), table_name="supplier_catalog_items")
    op.drop_index(op.f("ix_supplier_catalog_items_supplier_name"), table_name="supplier_catalog_items")
    op.drop_index(op.f("ix_supplier_catalog_items_product_name"), table_name="supplier_catalog_items")
    op.drop_index(op.f("ix_supplier_catalog_items_manufacturer_part_number"), table_name="supplier_catalog_items")
    op.drop_table("supplier_catalog_items")
