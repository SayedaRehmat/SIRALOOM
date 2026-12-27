"""Room for variants that are not a sequence change, and for one report about several analyses.

* ``variants`` gets the kind of the variant and, for a variant that covers a stretch, its end. Two deletions with the
  same start and a different end are two variants, so "one row per position and alleles" is now asked of sequence
  variants only. ``canonical_key`` stays unique for all kinds.
* ``report_analyses`` names the further analyses of the case that a report includes.

The new index is built without locking the table, before the old rule is taken away, so at no moment is there no rule.
"""
import sqlalchemy as sa
from alembic import op

revision = "0082_variant_lanes"
down_revision = "0081_indexes_for_large_laboratories"
branch_labels = None
depends_on = None

POSITION = ["genome_build", "chromosome", "position", "reference", "alternate"]
INDEX = "uq_variants_small_position"
SMALL = sa.text("variant_class = 'SMALL_VARIANT'")
NAMES = {"uq": "uq_%(table_name)s_%(column_0_N_name)s"}


def _old_rule() -> str | None:
    """The name PostgreSQL gave the unnamed rule of 0001."""
    return next((rule["name"] for rule in sa.inspect(op.get_bind()).get_unique_constraints("variants")
                 if rule["column_names"] == POSITION), None)


def upgrade() -> None:
    postgresql = op.get_bind().dialect.name == "postgresql"
    # An interrupted upgrade is repeated from the start; the index part below commits what is above it.
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("variants")}
    if "variant_class" not in columns:
        op.add_column("variants", sa.Column("variant_class", sa.Text(), nullable=False, server_default="SMALL_VARIANT"))
    if "end_position" not in columns:
        op.add_column("variants", sa.Column("end_position", sa.BigInteger(), nullable=True))
    if not sa.inspect(op.get_bind()).has_table("report_analyses"):
        op.create_table(
            "report_analyses",
            sa.Column("report_id", sa.Uuid(), sa.ForeignKey("reports.id"), primary_key=True),
            sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id"), primary_key=True),
        )
        op.create_index("ix_report_analyses_analysis", "report_analyses", ["analysis_id"])
    if postgresql:
        with op.get_context().autocommit_block():
            if op.get_bind().scalar(sa.text("SELECT NOT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"),
                                    {"name": INDEX}):
                op.drop_index(INDEX, table_name="variants", postgresql_concurrently=True)
            op.create_index(INDEX, "variants", POSITION, unique=True, postgresql_where=SMALL,
                            postgresql_concurrently=True, if_not_exists=True)
        old = _old_rule()
        if old:
            op.drop_constraint(old, "variants", type_="unique")
        return
    op.create_index(INDEX, "variants", POSITION, unique=True, sqlite_where=SMALL)
    with op.batch_alter_table("variants", naming_convention=NAMES) as batch:
        batch.drop_constraint(_old_rule() or "uq_variants_" + "_".join(POSITION), type_="unique")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.scalar(sa.text("SELECT count(*) FROM variants WHERE variant_class <> 'SMALL_VARIANT'")):
        raise RuntimeError("The database holds variants the older version cannot store. Restore the backup made before the upgrade.")
    if bind.scalar(sa.text("SELECT count(*) FROM report_analyses")):
        raise RuntimeError("The database holds reports about several analyses. Restore the backup made before the upgrade.")
    op.drop_index("ix_report_analyses_analysis", table_name="report_analyses")
    op.drop_table("report_analyses")
    with op.batch_alter_table("variants") as batch:
        batch.create_unique_constraint("uq_variants_position", POSITION)
    op.drop_index(INDEX, table_name="variants")
    with op.batch_alter_table("variants") as batch:
        batch.drop_column("end_position")
        batch.drop_column("variant_class")
