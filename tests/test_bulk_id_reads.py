"""Exome-scale id sets must not exceed database bind-parameter limits.

AWS trio run: GET /analyses/{id}/triage returned 500 with psycopg "number of parameters must be
between 0 and 65535" (78,890 variant ids in one IN list). Every statement must stay well below it.
"""
from uuid import uuid4

from sqlalchemy import create_engine, event, insert
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.bulk import rows_by_ids, variant_sort_key
from backend.app.infrastructure.db.models import Variant


def test_rows_by_ids_reads_more_ids_than_one_statement_allows(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'b.db'}")
    Base.metadata.create_all(engine)
    n = 70_000  # more ids than PostgreSQL accepts in one statement
    rows = [{"id": uuid4(), "genome_build": "GRCh38", "chromosome": "20", "position": n - i, "reference": "A",
             "alternate": "G", "normalization_status": "NORMALIZED", "canonical_key": f"GRCh38:20:{n - i}:A:G",
             "identifiers": {}} for i in range(n)]
    with Session(engine) as db:
        db.execute(insert(Variant), rows)
        db.commit()
        ids = [r["id"] for r in rows] * 2  # duplicates are read once
        largest = []

        @event.listens_for(engine, "before_cursor_execute")
        def count(conn, cursor, statement, parameters, context, executemany):
            largest.append(len(parameters or ()))

        found = sorted(rows_by_ids(db, Variant, Variant.id, ids), key=variant_sort_key)
    assert max(largest) <= 10_000 < 65_535
    assert len(found) == n and [v.position for v in found[:3]] == [1, 2, 3]
