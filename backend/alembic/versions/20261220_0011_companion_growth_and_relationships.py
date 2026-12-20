"""Add companion_profiles and user_relationships tables for developmental growth and family memory.

Revision ID: 20261220_0011
Revises: 20261202_0010
Create Date: 2026-12-20 15:05:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261220_0011"
down_revision: Union[str, Sequence[str], None] = "20261202_0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "companion_profiles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("companion_name", sa.String(length=120), nullable=False),
        sa.Column("boss_name", sa.String(length=120), nullable=False),
        sa.Column("maturity_stage", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("maturity_label", sa.String(length=120), nullable=False),
        sa.Column("experience_points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("interactions_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("learned_lessons_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_companion_profiles_user_id"), "companion_profiles", ["user_id"], unique=True)

    op.create_table(
        "user_relationships",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("person_name", sa.String(length=120), nullable=False),
        sa.Column("relation_role", sa.String(length=60), nullable=False),
        sa.Column("how_to_address", sa.String(length=120), nullable=False),
        sa.Column("respect_level", sa.String(length=40), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_relationships_user_id"), "user_relationships", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_user_relationships_user_id"), table_name="user_relationships")
    op.drop_table("user_relationships")
    op.drop_index(op.f("ix_companion_profiles_user_id"), table_name="companion_profiles")
    op.drop_table("companion_profiles")
