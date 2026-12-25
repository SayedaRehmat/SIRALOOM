"""Index annotations by (analysis, created_at, id) for keyset pagination of large analyses.

Revision ID: 0070_annotation_page_index
Revises: 0069_integration_messages
"""
from alembic import op

revision = "0070_annotation_page_index"
down_revision = "0069_integration_messages"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_annotations_analysis_created_id", "annotations", ["analysis_id", "created_at", "id"]
    )


def downgrade():
    op.drop_index("ix_annotations_analysis_created_id", table_name="annotations")
