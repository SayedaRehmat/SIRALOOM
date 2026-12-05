"""Versioned gene panels and case panel selection.

Revision ID: 0066_gene_panels
Revises: 0065_local_credentials
"""
from alembic import op
import sqlalchemy as sa

revision = "0066_gene_panels"
down_revision = "0065_local_credentials"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gene_panels",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_panel_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("genes", sa.JSON(), nullable=False),
        sa.Column("content_sha256", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "source", "source_panel_id", "version"),
        sa.CheckConstraint("source IN ('PANELAPP_GE', 'PANELAPP_AU', 'LABORATORY')", name="ck_gene_panels_source"),
    )
    op.create_table(
        "case_gene_panels",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("case_id", sa.Uuid(), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("gene_panel_id", sa.Uuid(), sa.ForeignKey("gene_panels.id"), nullable=False),
        sa.Column("selected_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("selected_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("case_id", "gene_panel_id"),
    )


def downgrade():
    op.drop_table("case_gene_panels")
    op.drop_table("gene_panels")
