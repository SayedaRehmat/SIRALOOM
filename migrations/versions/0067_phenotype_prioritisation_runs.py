"""Phenotype prioritisation runs (Exomiser).

Revision ID: 0067_phenotype_prioritisation_runs
Revises: 0066_gene_panels
"""
from alembic import op
import sqlalchemy as sa

revision = "0067_phenotype_prioritisation_runs"
down_revision = "0066_gene_panels"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "phenotype_prioritisation_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id"), nullable=False),
        sa.Column("case_id", sa.Uuid(), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resources.id"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("hpo_terms", sa.JSON(), nullable=False),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')", name="ck_ppr_status"),
    )
    op.create_index("ix_ppr_analysis", "phenotype_prioritisation_runs", ["analysis_id", "created_at"])


def downgrade():
    op.drop_index("ix_ppr_analysis", table_name="phenotype_prioritisation_runs")
    op.drop_table("phenotype_prioritisation_runs")
