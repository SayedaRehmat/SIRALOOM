"""What a new ClinVar release changed for the variants of a finished case."""
import sqlalchemy as sa
from alembic import op

revision = "0083_changed_variants_of_a_release"
down_revision = "0082_license_contacts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reanalysis_candidates", sa.Column("changed_variants", sa.Integer()))
    op.add_column("reanalysis_candidates", sa.Column("changes", sa.JSON()))


def downgrade() -> None:
    op.drop_column("reanalysis_candidates", "changes")
    op.drop_column("reanalysis_candidates", "changed_variants")
