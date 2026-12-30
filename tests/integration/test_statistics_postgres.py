import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.app.infrastructure.db import warm


@pytest.mark.integration
def test_the_database_knows_the_new_analysis_and_every_read_ahead_is_valid_sql():
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith(("postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration test requires DATABASE_URL")
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
    counted = text("SELECT sum(analyze_count) FROM pg_stat_user_tables WHERE relname = ANY(:t)")
    with Session(engine) as db:
        before = db.scalar(counted, {"t": list(warm.BULK_TABLES)})
        db.rollback()
        warm.refresh_statistics(db)
        db.execute(text("SELECT pg_stat_clear_snapshot()"))
        db.execute(text("SELECT pg_sleep(1)"))
        assert db.scalar(counted, {"t": list(warm.BULK_TABLES)}) >= before + len(warm.BULK_TABLES)
        analysis = uuid4()
        warm.bring_into_memory(db, analysis, [uuid4() for _ in range(warm.FEW)])
        assert (str(engine.url), analysis) in warm._read_at
