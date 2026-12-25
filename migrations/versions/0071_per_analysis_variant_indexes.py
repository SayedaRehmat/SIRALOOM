"""Index evidence by (analysis, variant).

Evidence building and ACMG assessment look these rows up per candidate variant within one analysis. Without an
(analysis_id, variant_id) index each lookup read every evidence row of the analysis (population observations and
classifications already have such an index through their unique constraints), so the per-variant time grew with
the analysis and the database: about 0.4 s per candidate on the validation laboratory (163 GB database) against 0.02 s on a small one.

Revision ID: 0071_per_analysis_variant_indexes
Revises: 0070_annotation_page_index
"""
from alembic import op

revision = "0071_per_analysis_variant_indexes"
down_revision = "0070_annotation_page_index"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_evidence_analysis_variant", "evidence", ["analysis_id", "variant_id"]),
)


def upgrade():
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade():
    for name, table, _columns in INDEXES:
        op.drop_index(name, table_name=table)
