"""Building report/triage rows must not hold every annotation payload in memory.

AWS real-data runs: the API process reached 6.7 GB and was killed by the kernel three times while
building rows for 78,890-variant cases (VEP payloads list every transcript).
"""
import tracemalloc
from uuid import uuid4

from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session

from backend.app.domain.variant_identity import canonical_key, stable_variant_uuid
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Organization, User, Variant
from backend.app.reporting.variant_report import build_variant_rows


def _peak(tmp_path, padding: int, n: int = 2_000) -> int:
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / f'm{padding}.db'}")
    Base.metadata.create_all(engine)
    transcript = {"transcript_id": "ENST00000000001.1", "gene_symbol": "GENE", "consequence_terms": ["intron_variant"],
                  "impact": "MODIFIER", "biotype": "protein_coding", "distance": 1234, "strand": 1, "padding": "x" * padding}
    payload = {"normalized": {"gene_symbol": "GENE", "transcript": "ENST00000000001.1", "effect": "intron_variant",
                              "consequences": [dict(transcript, transcript_id=f"ENST{i:011d}.1") for i in range(40)]}}
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="L")
        user = User(id=uuid4(), organization_id=org.id, display_name="U", role="bioinformatician", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=org.id, case_identifier="C", status="ACTIVE", clinical_context={},
                    language="en", created_by=user.id)
        analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                            workflow_version="2.1", status="REQUIRES_REVIEW", reference_build="GRCh38", configuration={})
        db.add_all([org, user, case, analysis]); db.commit()
        variants, annotations = [], []
        for i in range(n):
            key = canonical_key("GRCh38", "chr20", 1000 + i, "A", "G")
            vid = stable_variant_uuid(key)
            variants.append({"id": vid, "genome_build": "GRCh38", "chromosome": "20", "position": 1000 + i, "reference": "A",
                             "alternate": "G", "normalization_status": "NORMALIZED", "canonical_key": key, "identifiers": {}})
            annotations.append({"id": uuid4(), "variant_id": vid, "analysis_id": analysis.id, "provider_name": "VEP",
                                "provider_version": "116", "resource_name": "vep", "resource_version": "116", "payload": payload})
        db.execute(insert(Variant), variants)
        db.execute(insert(Annotation), annotations)
        db.commit()
        analysis_id = analysis.id
    with Session(engine) as db:
        tracemalloc.start()
        rows = build_variant_rows(db, analysis_id)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    assert len(rows) == n and rows[0]["gene"] == "GENE"
    return peak


def test_row_building_memory_does_not_grow_with_annotation_payload_size(tmp_path):
    small = _peak(tmp_path, 100)    # ~10 MB of payloads
    large = _peak(tmp_path, 2_000)  # ~170 MB of payloads
    # Payloads are reduced as they stream in: only a 50-row window is ever decoded at once.
    assert large - small < 25_000_000, (small, large)


def test_the_file_of_all_variants_is_sent_in_parts_and_in_the_order_of_the_input(tmp_path, monkeypatch):
    """The CSV of an exome came only after 72 s, longer than a browser or a proxy may wait; that of a genome, five million
    rows held at once, would have used all memory of the server."""
    import csv
    import io

    from backend.app.reporting import variant_report as report

    _peak(tmp_path, 10, n=50)
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'm10.db'}")
    with Session(engine) as db:
        analysis_id = db.query(Analysis).one().id
        order = [v.id for v in db.query(Variant).order_by(Variant.position.desc())]
        monkeypatch.setattr(report, "_manifest_order", lambda *_a: order)
        monkeypatch.setattr(report.iter_variant_rows, "__kwdefaults__", {"batch": 20})
        parts = list(report.stream_csv(db, analysis_id))
        assert len(parts) == 4 and parts[0].startswith(b"variant_id,")   # the first bytes at once
        rows = list(csv.DictReader(io.StringIO(b"".join(parts).decode())))
        assert [r["variant_id"] for r in rows] == [str(v) for v in order]
        assert {r["gene"] for r in rows} == {"GENE"}


def test_the_first_page_of_a_genome_does_not_count_all_its_rows(tmp_path):
    """Two counts of five million annotations and their frequencies took 50 s before the Variants tab showed anything."""
    from sqlalchemy import event

    from backend.app.infrastructure.db.models import WorkflowStep
    from backend.app.reporting.variant_report import variant_table_page

    _peak(tmp_path, 10, n=50)
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'm10.db'}")
    with Session(engine) as db:
        analysis_id = db.query(Analysis).one().id
        db.add(WorkflowStep(id=uuid4(), analysis_id=analysis_id, step_id="annotate", step_order=2, status="SUCCEEDED"))
        db.commit()
        statements = []
        event.listen(engine, "before_cursor_execute", lambda _c, _u, sql, *_a: statements.append(sql.lower()))
        first = variant_table_page(db, analysis_id)
        assert variant_table_page(db, analysis_id)["total"] == first["total"]
        assert not [s for s in statements if "count(" in s and ("from annotations" in s or "from population_obs" in s)]

        statements.clear()   # with a gene, only the candidates are read
        assert variant_table_page(db, analysis_id, gene="GENE")["total"] == first["total"]
        assert not [s for s in statements if "annotations.scope_facts" in s and "variant_id in" not in s]
