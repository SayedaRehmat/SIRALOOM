"""The online check of a license: when the list of canceled licenses was last read."""
import sqlalchemy as sa
from alembic import op

revision = "0082_license_contacts"
down_revision = "0081_indexes_for_large_laboratories"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "license_contacts",
        sa.Column("license_id", sa.Text(), primary_key=True),
        sa.Column("first_at", sa.DateTime(timezone=True), nullable=False),
        *(sa.Column(name, sa.DateTime(timezone=True)) for name in ("tried_at", "read_at", "list_of", "canceled_at")),
    )


def downgrade() -> None:
    op.drop_table("license_contacts")
