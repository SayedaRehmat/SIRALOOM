"""Small copy of what candidate selection reads, so it no longer opens every full annotation.

Revision ID: 0072_annotation_scope_facts
Revises: 0071_per_analysis_variant_indexes

The computed selection is also kept on the analysis, so review, sign-out and report reuse it.
Nullable and not back-filled: rows written earlier are read from the full annotation as before.
"""
import sqlalchemy as sa
from alembic import op

revision = "0072_annotation_scope_facts"
down_revision = "0071_per_analysis_variant_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("annotations", sa.Column("scope_facts", sa.JSON(), nullable=True))
    op.add_column("analyses", sa.Column("candidate_scope", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("analyses", "candidate_scope")
    op.drop_column("annotations", "scope_facts")
