"""Keep the genotype details of a partition apart from its variant list.

Revision ID: 0073_partition_call_details
Revises: 0072_annotation_scope_facts

The details of one whole genome are about 7.5 GB of JSON. They were stored in the same field as the list of
variants, so every check "does this variant belong to the case?" read all of it. Nullable and not back-filled:
partitions written earlier are read from the old field.
"""
import sqlalchemy as sa
from alembic import op

revision = "0073_partition_call_details"
down_revision = "0072_annotation_scope_facts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("analysis_partitions", sa.Column("call_details", sa.JSON(), nullable=True))
    op.add_column("analysis_partitions", sa.Column("span", sa.JSON(), nullable=True))
    op.add_column("annotations", sa.Column("sample_call", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("annotations", "sample_call")
    op.drop_column("analysis_partitions", "span")
    op.drop_column("analysis_partitions", "call_details")
