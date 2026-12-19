"""Add Step 4 3D Design & CAD Studio tables.

Revision ID: 20261201_0004
Revises: 20261201_0003
Create Date: 2026-12-01 14:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0004"
down_revision: Union[str, Sequence[str], None] = "20261201_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "cad_designs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("parent_design_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(length=12), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("scene_json", json_type, nullable=False),
        sa.Column("analysis_json", json_type, nullable=False),
        sa.Column("generation_meta_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cad_designs_project_id"), "cad_designs", ["project_id"], unique=False)
    op.create_index(op.f("ix_cad_designs_user_id"), "cad_designs", ["user_id"], unique=False)

    op.create_table(
        "cad_design_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("design_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("commit_note", sa.String(length=280), nullable=False),
        sa.Column("scene_json", json_type, nullable=False),
        sa.Column("analysis_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["design_id"], ["cad_designs.id",], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cad_design_versions_design_id"), "cad_design_versions", ["design_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_cad_design_versions_design_id"), table_name="cad_design_versions")
    op.drop_table("cad_design_versions")
    op.drop_index(op.f("ix_cad_designs_user_id"), table_name="cad_designs")
    op.drop_index(op.f("ix_cad_designs_project_id"), table_name="cad_designs")
    op.drop_table("cad_designs")
