"""Candidates reviewed and not reported."""
import sqlalchemy as sa
from alembic import op

revision = "0076_candidate_set_asides"
down_revision = "0075_annotation_identity_all"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "candidate_set_asides",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id"), nullable=False),
        sa.Column("variant_id", sa.Uuid(), sa.ForeignKey("variants.id"), nullable=False),
        sa.Column("reason_code", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
    )
    op.create_index("uq_candidate_set_aside_active", "candidate_set_asides", ["analysis_id", "variant_id"], unique=True,
                    postgresql_where=sa.text("withdrawn_at IS NULL"), sqlite_where=sa.text("withdrawn_at IS NULL"))


def downgrade() -> None:
    op.drop_table("candidate_set_asides")
