"""Erasing a patient's data on request: the proof, and the one permitted way past two append-only tables."""
import sqlalchemy as sa
from alembic import op

revision = "0079_patient_erasures"
down_revision = "0078_second_factor"
branch_labels = None
depends_on = None

FUNCTIONS = {
    "siraloom_reject_specimen_ploidy_revision_mutation": "specimen ploidy evidence revisions are append-only",
    "siraloom_reject_tool_execution_delete": "tool execution records are an immutable audit ledger",
}


def _functions(permitted: str) -> None:
    if op.get_bind().dialect.name == "postgresql":
        for name, words in FUNCTIONS.items():
            op.execute(f"CREATE OR REPLACE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN {permitted} "
                       f"RAISE EXCEPTION '{words}'; END; $$")


def upgrade() -> None:
    op.create_table(
        "patient_erasures",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("case_id", sa.Uuid()),
        sa.Column("identifier_digest", sa.Text(), nullable=False),
        sa.Column("legal_basis", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("removed", sa.JSON(), nullable=False),
        sa.Column("work", sa.JSON(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_patient_erasures_org", "patient_erasures", ["organization_id", "created_at"])
    # Set for one transaction by application/patient_erasure.py only; an update stays impossible.
    _functions("IF TG_OP = 'DELETE' AND current_setting('siraloom.erasing_patient', true) = 'on' THEN RETURN OLD; END IF;")


def downgrade() -> None:
    _functions("")
    op.drop_table("patient_erasures")
