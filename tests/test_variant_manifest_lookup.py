"""A question about a few variants must open only the partitions that can hold them, with the same answer."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from backend.app.auth.authorization import get_analysis_variant_ids
from backend.app.domain.sample_call import get_analysis_sample_call, get_analysis_sample_calls
from backend.app.domain.variant_manifest import in_input_order, outside_manifest, partition_span
from backend.app.infrastructure.db.models import Analysis, AnalysisPartition, Annotation, Base, Case, Organization, Variant


@pytest.fixture(params=["new", "old", "mixed"])
def genome(request):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org, case_id, analysis_id, user = uuid4(), uuid4(), uuid4(), uuid4()
    db.add(Organization(id=org, name="Lab"))
    db.add(Case(id=case_id, organization_id=org, case_identifier="C1", status="OPEN", created_by=user))
    db.add(Analysis(id=analysis_id, case_id=case_id, reference_build="GRCh38", status="RUNNING", workflow_id="w",
                    workflow_version="1", analysis_type="SNV_INDEL", configuration={}))
    # chr2 before chr10 before chr1: the order of the file, not of the alphabet
    variants = [Variant(id=uuid4(), genome_build="GRCh38", normalization_status="NORMALIZED", chromosome=c, position=p, reference="A", alternate="G",
                        canonical_key=f"GRCh38:{c}:{p}:A:G") for c in ("chr2", "chr10", "chr1") for p in range(10, 110, 10)]
    db.add_all(variants)
    for ordinal in range(0, 10):
        part = variants[ordinal * 3:ordinal * 3 + 3]
        calls = [{"variant_id": str(v.id), "genotype": f"0/1:{v.chromosome}:{v.position}"} for v in part]
        new = request.param == "new" or (request.param == "mixed" and ordinal % 2)
        metadata = {"variant_ids": [str(v.id) for v in part], **({} if new else {"sample_calls": calls})}
        db.add(AnalysisPartition(
            id=uuid4(), analysis_id=analysis_id, step_id="normalize", partition_key=str(ordinal), ordinal=ordinal,
            record_start=ordinal * 3, record_end=ordinal * 3 + 3, variant_count=3, status="SUCCEEDED",
            metadata_json=metadata, call_details={"sample_calls": calls} if new else None,
            span=partition_span(part) if new else None))
    foreign = Variant(id=uuid4(), genome_build="GRCh38", normalization_status="NORMALIZED", chromosome="chr2", position=35, reference="A", alternate="T",
                      canonical_key="GRCh38:chr2:35:A:T")
    db.add(foreign)
    db.commit()
    yield SimpleNamespace(db=db, analysis=db.get(Analysis, analysis_id), variants=variants, foreign=foreign,
                          kind=request.param, engine=engine)
    db.close()


def test_membership_equals_the_full_list(genome):
    ids = {v.id for v in genome.variants}
    assert get_analysis_variant_ids(genome.analysis, genome.db) == ids
    unknown = uuid4()
    assert outside_manifest(genome.db, genome.analysis, ids | {genome.foreign.id, unknown}) == {genome.foreign.id, unknown}
    assert outside_manifest(genome.db, genome.analysis, []) == set()


def test_every_genotype_is_found_alone_and_together(genome):
    everything = get_analysis_sample_calls(genome.db, genome.analysis.id)
    assert len(everything) == len(genome.variants)
    for variant in genome.variants:
        assert get_analysis_sample_call(genome.db, genome.analysis.id, variant.id) == everything[variant.id]
    assert get_analysis_sample_call(genome.db, genome.analysis.id, genome.foreign.id) is None


def test_the_copy_beside_the_annotation_is_used(genome):
    variant = genome.variants[4]
    genome.db.add(Annotation(id=uuid4(), variant_id=variant.id, analysis_id=genome.analysis.id, provider_name="vep",
                             provider_version="1", payload={}, sample_call={"variant_id": str(variant.id), "genotype": "copy"}))
    genome.db.commit()
    assert get_analysis_sample_call(genome.db, genome.analysis.id, variant.id)["genotype"] == "copy"


def test_input_order_is_the_order_of_the_file(genome):
    if genome.kind != "new":
        pytest.skip("only used when every partition has its span")
    ids = [v.id for v in genome.variants]
    assert in_input_order(genome.db, genome.analysis.id, set(ids)) == ids


def test_one_variant_opens_one_partition(genome):
    if genome.kind != "new":
        pytest.skip("only partitions with a span can be skipped")
    opened = []

    @event.listens_for(genome.engine, "before_cursor_execute")
    def count(_conn, _cursor, statement, parameters, _context, _many):
        if "call_details" in statement:
            opened.append(len(parameters))

    get_analysis_sample_call(genome.db, genome.analysis.id, genome.variants[7].id)
    assert opened == [1]
