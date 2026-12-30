"""Analytical validation studies: the evidence a laboratory has for each analysis it runs.

``validation_studies`` holds one study per analysis and laboratory: what was measured, against which reference
material, with which versions and limits, what came out, and the director's decision. A draft may be edited; an
approved study is never edited, so that an analysis can always show the validation as it stood when it ran. A changed
study is a new row naming the one it supersedes.
"""
import sqlalchemy as sa
from alembic import op

revision = "0085_validation_studies"
down_revision = "0084_variant_lanes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "validation_studies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("lane", sa.Text(), nullable=False),
        sa.Column("document_id", sa.Text(), nullable=False, server_default=""),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="DRAFT"),
        sa.Column("study", sa.JSON(), nullable=False),
        sa.Column("conclusion", sa.JSON(), nullable=False),
        sa.Column("supersedes_id", sa.Uuid(), sa.ForeignKey("validation_studies.id"), nullable=True),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sop_reference", sa.Text(), nullable=False, server_default=""),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_validation_studies_lane", "validation_studies", ["organization_id", "lane", "status"])


def downgrade() -> None:
    op.drop_index("ix_validation_studies_lane", table_name="validation_studies")
    op.drop_table("validation_studies")
