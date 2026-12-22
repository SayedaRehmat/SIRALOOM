"""Data source installations started from the setup page."""
import sqlalchemy as sa
from alembic import op

revision = "0077_data_source_installs"
down_revision = "0076_candidate_set_asides"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_source_installs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("source_path", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("step", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resources.id")),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_data_source_installs_org", "data_source_installs", ["organization_id", "created_at"])
    op.create_index("uq_data_source_install_open", "data_source_installs", ["organization_id", "source_key"], unique=True,
                    postgresql_where=sa.text("status IN ('WORKING','COPYING','CHECKING','AWAITING_APPROVAL')"),
                    sqlite_where=sa.text("status IN ('WORKING','COPYING','CHECKING','AWAITING_APPROVAL')"))


def downgrade() -> None:
    op.drop_table("data_source_installs")
