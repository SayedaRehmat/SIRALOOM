"""Two deletions with one start and different ends are two variants; a sequence change is still stored once."""
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.domain.variant_identity import canonical_key, span_canonical_key
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Variant

ROOT = Path(__file__).resolve().parents[1]


def _deletion(end):
    return Variant(id=uuid4(), genome_build="GRCh38", chromosome="7", position=100, end_position=end, reference="N",
                   alternate="<DEL>", variant_class="CNV", normalization_status="NORMALIZED",
                   canonical_key=span_canonical_key("hg38", "chr7", 100, end, "<del>"), identifiers={})


def _snv(key):
    return Variant(id=uuid4(), genome_build="GRCh38", chromosome="7", position=100, reference="A", alternate="G",
                   normalization_status="NORMALIZED", canonical_key=key, identifiers={})


def test_the_end_is_part_of_the_identity():
    assert span_canonical_key("hg38", "chr7", 100, 5000, "<del>") == "GRCh38:7:100-5000:<DEL>"
    assert span_canonical_key("GRCh38", "MT", 1, 9, "<DEL>").startswith("GRCh38:M:")
    assert canonical_key("GRCh38", "7", 100, "A", "G") == "GRCh38:7:100:A:G"
    for start, end, alternate in ((100, 99, "<DEL>"), (0, 5, "<DEL>"), (1, 5, "A"), (1, 5, "<>")):
        with pytest.raises(ValueError):
            span_canonical_key("GRCh38", "7", start, end, alternate)


def _holds(engine):
    with Session(engine) as db:
        db.add_all([_deletion(5000), _deletion(9000), _snv("GRCh38:7:100:A:G")])
        db.commit()
        assert db.query(Variant).filter_by(variant_class="CNV").count() == 2
        assert db.query(Variant).filter_by(canonical_key="GRCh38:7:100:A:G").one().end_position is None
    for repeated in (_deletion(5000), _snv("another key")):
        with Session(engine) as db, pytest.raises(IntegrityError):
            db.add(repeated)
            db.commit()


def test_the_model_keeps_both_deletions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    _holds(engine)


def _alembic(url, *arguments):
    done = subprocess.run([sys.executable, "-m", "alembic", *arguments], cwd=ROOT, capture_output=True, text=True, timeout=120,
                          env={**os.environ, "DATABASE_URL": url})
    assert done.returncode == 0, done.stderr


def upgrade_with_a_variant(url):
    """Used for PostgreSQL too (tests/integration)."""
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://"))
    _alembic(url, "upgrade", "0081_indexes_for_large_laboratories")
    with engine.begin() as db:
        db.execute(text("INSERT INTO variants (id, genome_build, chromosome, position, reference, alternate, normalization_status, "
                        "canonical_key, identifiers, created_at) VALUES (:id, 'GRCh38', '1', 5, 'A', 'G', 'NORMALIZED', 'k', '{}', "
                        "'2026-01-01')"), {"id": uuid4().hex})
    _alembic(url, "upgrade", "head")
    with engine.connect() as db:
        assert db.execute(text("SELECT variant_class, end_position FROM variants")).all() == [("SMALL_VARIANT", None)]
    columns = [u["column_names"] for u in inspect(engine).get_unique_constraints("variants")]
    assert ["genome_build", "chromosome", "position", "reference", "alternate"] not in columns
    _alembic(url, "downgrade", "0081_indexes_for_large_laboratories")
    assert "variant_class" not in {c["name"] for c in inspect(engine).get_columns("variants")}
    _alembic(url, "upgrade", "head")
    _holds(engine)
    engine.dispose()


def test_an_existing_database_is_upgraded_and_keeps_its_variants(tmp_path):
    upgrade_with_a_variant(f"sqlite:///{tmp_path}/m.db")
