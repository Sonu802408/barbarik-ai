"""Add Step 7 Firmware, Software & Embedded Development Lab tables.

Revision ID: 20261201_0007
Revises: 20261201_0006
Create Date: 2026-12-01 14:43:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0007"
down_revision: Union[str, Sequence[str], None] = "20261201_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "firmware_projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("circuit_design_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("board_id", sa.String(length=80), nullable=False),
        sa.Column("framework", sa.String(length=60), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("port_name", sa.String(length=80), nullable=False),
        sa.Column("files_json", json_type, nullable=False),
        sa.Column("settings_json", json_type, nullable=False),
        sa.Column("build_logs_json", json_type, nullable=False),
        sa.Column("comm_config_json", json_type, nullable=False),
        sa.Column("companion_app_json", json_type, nullable=False),
        sa.Column("tinyml_config_json", json_type, nullable=False),
        sa.Column("ota_manifest_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["circuit_design_id"], ["circuit_designs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_firmware_projects_project_id"), "firmware_projects", ["project_id"], unique=False)
    op.create_index(op.f("ix_firmware_projects_user_id"), "firmware_projects", ["user_id"], unique=False)

    op.create_table(
        "firmware_releases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("firmware_project_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("changelog", sa.Text(), nullable=False),
        sa.Column("build_status", sa.String(length=40), nullable=False),
        sa.Column("target_binary_produced", sa.Boolean(), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("hmac_signature", sa.String(length=128), nullable=False),
        sa.Column("estimated_flash_bytes", sa.Integer(), nullable=False),
        sa.Column("estimated_ram_bytes", sa.Integer(), nullable=False),
        sa.Column("manifest_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["firmware_project_id"], ["firmware_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_firmware_releases_firmware_project_id"), "firmware_releases", ["firmware_project_id"], unique=False)
    op.create_index(op.f("ix_firmware_releases_user_id"), "firmware_releases", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_firmware_releases_user_id"), table_name="firmware_releases")
    op.drop_index(op.f("ix_firmware_releases_firmware_project_id"), table_name="firmware_releases")
    op.drop_table("firmware_releases")
    op.drop_index(op.f("ix_firmware_projects_user_id"), table_name="firmware_projects")
    op.drop_index(op.f("ix_firmware_projects_project_id"), table_name="firmware_projects")
    op.drop_table("firmware_projects")
