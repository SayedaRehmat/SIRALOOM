"""Email messages: which message was sent by email, and who wants them."""
import sqlalchemy as sa
from alembic import op

revision = "0080_email_messages"
down_revision = "0079_patient_erasures"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("notifications", sa.Column("emailed_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("email_messages", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("users", "email_messages")
    op.drop_column("notifications", "emailed_at")
