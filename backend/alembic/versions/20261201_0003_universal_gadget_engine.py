"""Add Universal Gadget Engineering Engine analyses and knowledge base tables.

Revision ID: 20261201_0003
Revises: 20261201_0002
Create Date: 2026-12-01 13:55:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0003"
down_revision: Union[str, Sequence[str], None] = "20261201_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "gadget_concept_analyses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("idea_prompt", sa.Text(), nullable=False),
        sa.Column("reference_product", sa.Text(), nullable=False),
        sa.Column("attachments_json", json_type, nullable=False),
        sa.Column("requirements_json", json_type, nullable=False),
        sa.Column("domains_json", json_type, nullable=False),
        sa.Column("feasibility_json", json_type, nullable=False),
        sa.Column("breakdown_json", json_type, nullable=False),
        sa.Column("alternatives_json", json_type, nullable=False),
        sa.Column("roadmap_json", json_type, nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=True),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_gadget_concept_analyses_conversation_id"), "gadget_concept_analyses", ["conversation_id"], unique=False)
    op.create_index(op.f("ix_gadget_concept_analyses_project_id"), "gadget_concept_analyses", ["project_id"], unique=False)
    op.create_index(op.f("ix_gadget_concept_analyses_user_id"), "gadget_concept_analyses", ["user_id"], unique=False)

    op.create_table(
        "engineering_knowledge",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column("entry_type", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("domain", sa.String(length=80), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("specs_json", json_type, nullable=False),
        sa.Column("applicable_domains_json", json_type, nullable=False),
        sa.Column("source_reference", sa.String(length=240), nullable=False),
        sa.Column("tags_json", json_type, nullable=False),
        sa.Column("is_curated", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_engineering_knowledge_domain"), "engineering_knowledge", ["domain"], unique=False)
    op.create_index(op.f("ix_engineering_knowledge_entry_type"), "engineering_knowledge", ["entry_type"], unique=False)
    op.create_index(op.f("ix_engineering_knowledge_name"), "engineering_knowledge", ["name"], unique=False)
    op.create_index(op.f("ix_engineering_knowledge_slug"), "engineering_knowledge", ["slug"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_engineering_knowledge_slug"), table_name="engineering_knowledge")
    op.drop_index(op.f("ix_engineering_knowledge_name"), table_name="engineering_knowledge")
    op.drop_index(op.f("ix_engineering_knowledge_entry_type"), table_name="engineering_knowledge")
    op.drop_index(op.f("ix_engineering_knowledge_domain"), table_name="engineering_knowledge")
    op.drop_table("engineering_knowledge")

    op.drop_index(op.f("ix_gadget_concept_analyses_user_id"), table_name="gadget_concept_analyses")
    op.drop_index(op.f("ix_gadget_concept_analyses_project_id"), table_name="gadget_concept_analyses")
    op.drop_index(op.f("ix_gadget_concept_analyses_conversation_id"), table_name="gadget_concept_analyses")
    op.drop_table("gadget_concept_analyses")
