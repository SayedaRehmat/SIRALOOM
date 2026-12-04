"""Built-in installation accounts for infrastructure-independent identity.

Revision ID: 0065_local_credentials
Revises: 0064_case_scoped_tool_executions
"""
from alembic import op
import sqlalchemy as sa


revision = "0065_local_credentials"
down_revision = "0064_case_scoped_tool_executions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "local_credentials",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="ACTIVE"),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'DISABLED')", name="ck_local_credentials_status"),
        sa.CheckConstraint("email = lower(email)", name="ck_local_credentials_email_lower"),
    )


def downgrade():
    op.drop_table("local_credentials")
