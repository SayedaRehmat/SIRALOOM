"""LIMS / hospital integration: machine credentials and the HL7 v2 / FHIR message log.

Revision ID: 0069_integration_messages
Revises: 0068_laboratory_policies
"""
from alembic import op
import sqlalchemy as sa

revision = "0069_integration_messages"
down_revision = "0068_laboratory_policies"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "integration_credentials",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("key_sha256", sa.Text(), nullable=False, unique=True),
        sa.Column("key_prefix", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "integration_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("protocol", sa.Text(), nullable=False),
        sa.Column("message_type", sa.Text(), nullable=False),
        sa.Column("control_id", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("case_id", sa.Uuid(), sa.ForeignKey("cases.id")),
        sa.Column("report_id", sa.Uuid(), sa.ForeignKey("reports.id")),
        sa.Column("placer_order_number", sa.Text()),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("response", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction IN ('INBOUND', 'OUTBOUND')", name="ck_integration_message_direction"),
        sa.UniqueConstraint("organization_id", "direction", "control_id", name="uq_integration_message"),
    )
    op.create_index("ix_integration_message_delivery", "integration_messages", ["direction", "status", "next_attempt_at"])


def downgrade():
    op.drop_index("ix_integration_message_delivery", table_name="integration_messages")
    op.drop_table("integration_messages")
    op.drop_table("integration_credentials")
