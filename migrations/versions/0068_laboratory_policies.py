"""Versioned laboratory policies (validated caller pipelines and other SOP-backed settings).

Revision ID: 0068_laboratory_policies
Revises: 0067_phenotype_prioritisation_runs
"""
from alembic import op
import sqlalchemy as sa

revision = "0068_laboratory_policies"
down_revision = "0067_phenotype_prioritisation_runs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "laboratory_policies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("policy_key", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("sop_reference", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'RETIRED')", name="ck_laboratory_policy_status"),
        sa.UniqueConstraint("organization_id", "policy_key", "version", name="uq_laboratory_policy_version"),
    )
    op.create_index("ix_laboratory_policy_active", "laboratory_policies", ["organization_id", "policy_key", "status"])


def downgrade():
    op.drop_index("ix_laboratory_policy_active", table_name="laboratory_policies")
    op.drop_table("laboratory_policies")
