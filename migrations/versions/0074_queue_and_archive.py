"""Urgent cases, and archived analyses.

Revision ID: 0074_queue_and_archive
Revises: 0073_partition_call_details
"""
import sqlalchemy as sa
from alembic import op

revision = "0074_queue_and_archive"
down_revision = "0073_partition_call_details"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("cases", sa.Column("priority", sa.Text(), nullable=False, server_default="ROUTINE"))
    op.add_column("analyses", sa.Column("archive", sa.JSON(), nullable=True))
    op.create_table(
        "archived_variants",
        sa.Column("variant_id", sa.Uuid(), sa.ForeignKey("variants.id"), primary_key=True),
        sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id"), primary_key=True),
    )
    op.create_index("ix_archived_variants_analysis", "archived_variants", ["analysis_id"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Lets the disk check count space that archiving freed inside the database files. Not every managed
        # database allows it; without it that space is simply not counted.
        try:
            with bind.begin_nested():
                bind.execute(sa.text("CREATE EXTENSION IF NOT EXISTS pg_freespacemap"))
        except sa.exc.DBAPIError:
            pass


def downgrade():
    op.drop_table("archived_variants")
    op.drop_column("analyses", "archive")
    op.drop_column("cases", "priority")
