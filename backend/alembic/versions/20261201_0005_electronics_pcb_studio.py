"""Add Step 5 Electronics, Circuit & PCB Design Studio tables.

Revision ID: 20261201_0005
Revises: 20261201_0004
Create Date: 2026-12-01 14:22:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0005"
down_revision: Union[str, Sequence[str], None] = "20261201_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "electronic_components",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("manufacturer", sa.String(length=120), nullable=False),
        sa.Column("part_number", sa.String(length=120), nullable=False),
        sa.Column("package", sa.String(length=80), nullable=False),
        sa.Column("footprint", sa.String(length=160), nullable=False),
        sa.Column("symbol_type", sa.String(length=60), nullable=False),
        sa.Column("datasheet_url", sa.String(length=400), nullable=False),
        sa.Column("source_reference", sa.String(length=240), nullable=False),
        sa.Column("ratings_json", json_type, nullable=False),
        sa.Column("pins_json", json_type, nullable=False),
        sa.Column("is_curated", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_electronic_components_category"), "electronic_components", ["category"], unique=False)
    op.create_index(op.f("ix_electronic_components_name"), "electronic_components", ["name"], unique=False)
    op.create_index(op.f("ix_electronic_components_part_number"), "electronic_components", ["part_number"], unique=False)
    op.create_index(op.f("ix_electronic_components_slug"), "electronic_components", ["slug"], unique=True)

    op.create_table(
        "circuit_designs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("schematic_json", json_type, nullable=False),
        sa.Column("pcb_json", json_type, nullable=False),
        sa.Column("erc_drc_json", json_type, nullable=False),
        sa.Column("power_safety_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_circuit_designs_project_id"), "circuit_designs", ["project_id"], unique=False)
    op.create_index(op.f("ix_circuit_designs_user_id"), "circuit_designs", ["user_id"], unique=False)

    op.create_table(
        "datasheet_documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("project_file_id", sa.String(length=36), nullable=True),
        sa.Column("component_id", sa.String(length=36), nullable=True),
        sa.Column("filename", sa.String(length=240), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("extracted_specs_json", json_type, nullable=False),
        sa.Column("pages_text_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["component_id"], ["electronic_components.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_file_id"], ["project_files.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_datasheet_documents_project_id"), "datasheet_documents", ["project_id"], unique=False)
    op.create_index(op.f("ix_datasheet_documents_user_id"), "datasheet_documents", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_datasheet_documents_user_id"), table_name="datasheet_documents")
    op.drop_index(op.f("ix_datasheet_documents_project_id"), table_name="datasheet_documents")
    op.drop_table("datasheet_documents")
    op.drop_index(op.f("ix_circuit_designs_user_id"), table_name="circuit_designs")
    op.drop_index(op.f("ix_circuit_designs_project_id"), table_name="circuit_designs")
    op.drop_table("circuit_designs")
    op.drop_index(op.f("ix_electronic_components_slug"), table_name="electronic_components")
    op.drop_index(op.f("ix_electronic_components_part_number"), table_name="electronic_components")
    op.drop_index(op.f("ix_electronic_components_name"), table_name="electronic_components")
    op.drop_index(op.f("ix_electronic_components_category"), table_name="electronic_components")
    op.drop_table("electronic_components")
