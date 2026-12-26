"""Indexes that a laboratory with many cases needs.

Without the first one the review list of one exome read the ACMG assessments of all cases of the laboratory: with 90
exomes it took two minutes. Built without locking the tables, so the laboratory can go on working.
"""
from alembic import op

revision = "0081_indexes_for_large_laboratories"
down_revision = "0080_email_messages"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_acmg_assessments_analysis_variant", "acmg_assessments", ["analysis_id", "variant_id"]),
    ("ix_audit_events_analysis", "audit_events", ["analysis_id", "occurred_at"]),
    ("ix_audit_events_occurred", "audit_events", ["occurred_at", "id"]),
    ("ix_artifacts_case", "artifacts", ["case_id"]),
    ("ix_analyses_case", "analyses", ["case_id"]),
    ("ix_classifications_variant", "classifications", ["variant_id"]),
    ("ix_reports_analysis", "reports", ["analysis_id"]),
    ("ix_notifications_case", "notifications", ["case_id"]),
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        for name, table, columns in INDEXES:
            op.create_index(name, table, columns)
        return
    with op.get_context().autocommit_block():
        for name, table, columns in INDEXES:
            op.create_index(name, table, columns, postgresql_concurrently=True, if_not_exists=True)


def downgrade() -> None:
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table, if_exists=True)
