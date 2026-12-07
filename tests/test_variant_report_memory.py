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
