from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from backend.app.infrastructure.db import warm
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.bulk import Among
from backend.app.infrastructure.db.models import Variant


def _variant(position):
    return Variant(id=uuid4(), genome_build="GRCh38", chromosome="chr1", position=position, reference="A", alternate="G",
                   normalization_status="NORMALIZED", canonical_key=f"k{position}")


def test_many_ids_find_the_same_rows_and_are_one_parameter_in_postgresql():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[Variant.__table__])
    with Session(engine) as db:
        rows = [_variant(n) for n in range(5)]
        db.add_all(rows)
        db.commit()
        for wanted in (rows[1:3], rows[:1], []):          # not remembered from the query before
            ids = {v.id for v in wanted}
            assert set(db.scalars(select(Variant.id).where(Among(Variant.id, ids)))) == ids
    compiled = select(Variant.id).where(Among(Variant.id, [uuid4(), uuid4()])).compile(dialect=postgresql.dialect())
    assert "ANY (" in str(compiled) and len(compiled.params) == 1


def test_reading_ahead_never_stops_a_page(monkeypatch):
    said = []
    monkeypatch.setattr(warm.log, "warning", lambda message, *_: said.append(message))

    class Broken:
        dialect, url = SimpleNamespace(name="postgresql"), "x"

        def connect(self):
            raise RuntimeError("no connection left")

    warm.bring_into_memory(SimpleNamespace(get_bind=lambda: Broken()), uuid4(), [uuid4() for _ in range(warm.FEW)])
    assert len(said) == 1 and "not read ahead" in said[0]
