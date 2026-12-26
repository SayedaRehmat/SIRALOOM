"""The review list of one exome read the ACMG assessments of every case of the laboratory: two minutes with 90 exomes."""
import importlib
import re
from pathlib import Path

from sqlalchemy import PrimaryKeyConstraint, UniqueConstraint

import backend.app.infrastructure.db.models as models  # noqa: F401
from backend.app.infrastructure.db.base import Base

# One row, or more, for each variant of each analysis.
LARGE = ("acmg_assessments", "annotations", "evidence", "population_observations", "candidate_set_asides", "classifications",
         "segregation_observations", "resource_execution_records", "analysis_partitions", "audit_events")


def _first_columns(table):
    keys = [*table.indexes, *(c for c in table.constraints if isinstance(c, (UniqueConstraint, PrimaryKeyConstraint)))]
    return {list(k.columns)[0].name for k in keys if len(list(k.columns))}


def test_the_rows_of_one_analysis_are_found_without_reading_those_of_all_others():
    migrations = "\n".join(p.read_text() for p in Path("migrations/versions").glob("0*.py"))
    for name in LARGE:
        table = Base.metadata.tables[name]
        in_migration = re.search(rf'"{name}",\s*\[\s*"analysis_id"', migrations)
        assert "analysis_id" in _first_columns(table) or in_migration, name


def test_the_migration_and_the_models_name_the_same_indexes():
    migration = importlib.import_module("migrations.versions.0081_indexes_for_large_laboratories")
    for index, table, columns in migration.INDEXES:
        found = {i.name: [c.name for c in i.columns] for i in Base.metadata.tables[table].indexes}
        assert found.get(index) == columns
