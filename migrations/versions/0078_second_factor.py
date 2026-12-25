"""Second sign-in step for built-in accounts."""
import sqlalchemy as sa
from alembic import op

revision = "0078_second_factor"
down_revision = "0077_data_source_installs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("local_credentials", sa.Column("second_factor_secret", sa.Text()))
    op.add_column("local_credentials", sa.Column("second_factor_since", sa.DateTime(timezone=True)))
    op.add_column("local_credentials", sa.Column("second_factor_last_step", sa.BigInteger()))
    op.add_column("local_credentials", sa.Column("recovery_codes", sa.JSON()))


def downgrade() -> None:
    for name in ("recovery_codes", "second_factor_last_step", "second_factor_since", "second_factor_secret"):
        op.drop_column("local_credentials", name)
