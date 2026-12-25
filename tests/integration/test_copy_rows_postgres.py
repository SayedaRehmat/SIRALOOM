"""Rows written as COPY text in a helper must be stored exactly like rows stored one by one."""
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import JSON, Column, DateTime, Float, Integer, MetaData, Table, Text, Uuid, create_engine, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.bulk import CopyRows, bulk_insert, copy_insert, json_text


@pytest.mark.integration
def test_copy_text_and_row_insert_store_the_same_values():
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith(("postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration test requires DATABASE_URL")
    engine, metadata = create_engine(url), MetaData()

    class Model:
        __table__ = Table(f"copy_rows_{uuid4().hex[:8]}", metadata, Column("way", Text), Column("variant_id", Uuid),
                          Column("code", Text), Column("count", Integer), Column("af", Float(53)), Column("meta", JSON),
                          Column("at", DateTime(timezone=True)))

    now = datetime(2026, 12, 22, 14, 5, 6, 123456, tzinfo=timezone.utc)
    ids = [uuid4() for _ in range(4)]
    values = [
        ("plain", 3, 1.3681462712541523e-06, json_text({"a": 'quote " and \\ and \n line', "b": "é"}), now),
        ("tab\tnewline\nreturn\rback\\slash \\N", 0, 0.0, {"x": [1, None, "t\tb"]}, None),
        ("", None, None, None, now),
        ("\\N", 2**31 - 1, 1.0, {}, now),
    ]
    rows = [dict(variant_id=i, code=c, count=n, af=af, meta=meta, at=at) for i, (c, n, af, meta, at) in zip(ids, values)]
    metadata.create_all(engine)
    try:
        with Session(engine) as db:
            assert bulk_insert(db, Model, [{"way": "rows", **r} for r in rows]) == 4
            text = CopyRows.encode(Model, [{"way": "text", **r} for r in rows])
            assert copy_insert(db, Model, text) == 4
            columns = [c for c in Model.__table__.c if c.name != "way"]
            stored = {way: db.execute(select(*columns).where(Model.__table__.c.way == way).order_by(Model.__table__.c.variant_id)).all()
                      for way in ("rows", "text")}
            assert stored["rows"] == stored["text"]
            left = text.without(("variant_id", "code"), {(str(ids[0]), "plain"), (str(ids[2]), "other")})
            assert left.count == 3 and str(ids[0]) not in left.data.decode()
            assert copy_insert(db, Model, CopyRows.encode(Model, [])) == 0
    finally:
        metadata.drop_all(engine)
