"""Add Step 6 Advanced Engineering Simulation Lab tables.

Revision ID: 20261201_0006
Revises: 20261201_0005
Create Date: 2026-12-01 14:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0006"
down_revision: Union[str, Sequence[str], None] = "20261201_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("cad_design_id", sa.String(length=36), nullable=True),
        sa.Column("cad_version", sa.Integer(), nullable=True),
        sa.Column("circuit_design_id", sa.String(length=36), nullable=True),
        sa.Column("circuit_version", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("domain", sa.String(length=60), nullable=False),
        sa.Column("simulation_type", sa.String(length=80), nullable=False),
        sa.Column("requested_engine", sa.String(length=80), nullable=False),
        sa.Column("actual_solver", sa.String(length=120), nullable=False),
        sa.Column("execution_mode", sa.String(length=40), nullable=False),
        sa.Column("ran_real_solver", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("progress_pct", sa.Integer(), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("inputs_json", json_type, nullable=False),
        sa.Column("assumptions_json", json_type, nullable=False),
        sa.Column("results_json", json_type, nullable=False),
        sa.Column("report_json", json_type, nullable=False),
        sa.Column("logs_json", json_type, nullable=False),
        sa.Column("artifacts_json", json_type, nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["cad_design_id"], ["cad_designs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["circuit_design_id"], ["circuit_designs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_simulation_runs_domain"), "simulation_runs", ["domain"], unique=False)
    op.create_index(op.f("ix_simulation_runs_project_id"), "simulation_runs", ["project_id"], unique=False)
    op.create_index(op.f("ix_simulation_runs_simulation_type"), "simulation_runs", ["simulation_type"], unique=False)
    op.create_index(op.f("ix_simulation_runs_status"), "simulation_runs", ["status"], unique=False)
    op.create_index(op.f("ix_simulation_runs_user_id"), "simulation_runs", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_simulation_runs_user_id"), table_name="simulation_runs")
    op.drop_index(op.f("ix_simulation_runs_status"), table_name="simulation_runs")
    op.drop_index(op.f("ix_simulation_runs_simulation_type"), table_name="simulation_runs")
    op.drop_index(op.f("ix_simulation_runs_project_id"), table_name="simulation_runs")
    op.drop_index(op.f("ix_simulation_runs_domain"), table_name="simulation_runs")
    op.drop_table("simulation_runs")
