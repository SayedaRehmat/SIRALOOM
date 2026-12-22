"""The annotation identity index covers every row.

With the partial index PostgreSQL could not use it for a question that does not name the resource, and read the
annotations of the same variants in all earlier analyses instead: each new genome became slower than the last.
Rows without a resource never conflict with each other (NULLs are distinct), so uniqueness is unchanged.

Revision ID: 0075_annotation_identity_all
Revises: 0074_queue_and_archive
"""
import sqlalchemy as sa
from alembic import op

revision = "0075_annotation_identity_all"
down_revision = "0074_queue_and_archive"
branch_labels = None
depends_on = None

NAME = "uq_annotations_observation_identity"
COLUMNS = ["analysis_id", "variant_id", "provider_name", "provider_version", "resource_id", "resource_version"]


def upgrade():
    op.create_index(f"{NAME}_new", "annotations", COLUMNS, unique=True)
    op.drop_index(NAME, table_name="annotations")
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER INDEX {NAME}_new RENAME TO {NAME}")
    else:
        op.create_index(NAME, "annotations", COLUMNS, unique=True)
        op.drop_index(f"{NAME}_new", table_name="annotations")


def downgrade():
    op.drop_index(NAME, table_name="annotations")
    predicate = sa.text("resource_id IS NOT NULL")
    op.create_index(NAME, "annotations", COLUMNS, unique=True, postgresql_where=predicate, sqlite_where=predicate)
