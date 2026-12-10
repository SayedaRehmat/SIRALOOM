"""PostgreSQL proof that partition variants are persisted in bulk, idempotently and in order."""
import os
import time
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Variant
from backend.app.workflows.variant import _persist_canonical_variants


@pytest.mark.integration
def test_bulk_persist_is_ordered_idempotent_and_reuses_existing_ids():
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url.startswith(("postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration test requires DATABASE_URL")
    engine = create_engine(database_url)
    chromosome = f"T{time.time_ns()}"  # isolates this run's rows
    batch = [SimpleNamespace(genome_build="GRCh38", chromosome=chromosome, position=1000 + i,
                             reference="A", alternate="G") for i in range(5000)]
    batch.append(batch[10])  # a repeated record keeps its position in the result
    try:
        with Session(engine) as db:
            first = _persist_canonical_variants(db, batch, "GRCh38")
            db.commit()
        with Session(engine) as db:
            started = time.perf_counter()
            second = _persist_canonical_variants(db, batch, "GRCh38")
            elapsed = time.perf_counter() - started
            db.commit()
            stored = db.scalar(select(func.count()).select_from(Variant).where(Variant.chromosome == chromosome))
        assert first == second
        assert first[-1] == first[10]
        assert stored == 5000
        assert elapsed < 5  # one lookup per 1000 keys, not one query per variant
    finally:
        with Session(engine) as db:
            db.query(Variant).filter(Variant.chromosome == chromosome).delete(synchronize_session=False)
            db.commit()
