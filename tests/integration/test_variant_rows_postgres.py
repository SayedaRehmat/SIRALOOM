"""The per-partition lookup must not depend on what PostgreSQL believes about an analysis it has no statistics for."""
import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Column, Index, MetaData, Table, Text, Uuid, create_engine, event, text
from sqlalchemy.orm import Session, registry

from backend.app.infrastructure.db.probe import variant_rows


@pytest.mark.integration
def test_lookup_answers_from_the_index_for_an_unknown_analysis():
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith(("postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration test requires DATABASE_URL")
    engine = create_engine(url)
    name = f"probe_rows_{uuid4().hex[:8]}"
    metadata, mapper = MetaData(), registry()

    class Row:
        pass

    table = Table(name, metadata, Column("id", Uuid, primary_key=True), Column("analysis_id", Uuid),
                  Column("variant_id", Uuid), Column("provider", Text), Index(f"ix_{name}", "analysis_id", "variant_id", "provider"),
                  Index(f"iv_{name}", "variant_id"))
    mapper.map_imperatively(Row, table)
    metadata.create_all(engine)
    try:
        insert = (f"insert into {name} select gen_random_uuid(), md5('a'||n)::uuid, md5('v'||v)::uuid, 'VEP' "
                  "from generate_series({0},{1}) n, generate_series(1,20000) v")
        with engine.begin() as connection:
            connection.execute(text(f"alter table {name} set (autovacuum_enabled=off)"))
            connection.execute(text(insert.format(1, 4)))
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.execute(text(f"vacuum analyze {name}"))
        with engine.begin() as connection:
            connection.execute(text(insert.format(5, 5)))   # the analysis being written: no statistics yet
            analysis = connection.execute(text("select md5('a5')::uuid")).scalar()
            wanted = list(connection.execute(text("select md5('v'||v)::uuid from generate_series(1,500) v")).scalars())
        statements = []
        event.listen(engine, "before_cursor_execute", lambda c, cur, sql, params, ctx, many: statements.append((sql, params)))
        with Session(engine) as db:
            rows = variant_rows(db, Row, UUID(str(analysis)), [*wanted, uuid4()], (Row.variant_id, Row.provider), Row.provider == "VEP")
            assert sorted(rows) == sorted((v, "VEP") for v in wanted)
            sql, params = statements[-1]
            plan = "\n".join(db.connection().exec_driver_sql("explain (analyze, costs off) " + sql, params).scalars())
        assert f"ix_{name}" in plan and "loops=501" in plan and "Removed by Filter" not in plan
        assert variant_rows(None, Row, analysis, [], (Row.variant_id,)) == []
    finally:
        metadata.drop_all(engine)
