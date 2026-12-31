import json
from uuid import uuid4

import pytest

from backend.app.api.v1.analyses import list_variants
from backend.app.infrastructure.db.models import AnalysisPartition, Annotation, Case, PopulationObservation, Resource, WorkflowStep
from backend.app.reporting.variant_report import build_variant_rows, stream_json
from tests.test_review_queue import seed


@pytest.mark.parametrize("manifest_value", [[], None, "malformed", 42])
def test_present_malformed_normalization_manifest_prevents_annotation_fallback(manifest_value):
    db, principal, analysis, _variant = seed()
    db.add(AnalysisPartition(
        id=uuid4(), analysis_id=analysis.id, step_id="normalize",
        partition_key="0:0", ordinal=0, record_start=0, record_end=0,
        variant_count=0, status="SUCCEEDED", metadata_json={"variant_ids": manifest_value},
    ))
    db.commit()

    assert list_variants(analysis.id, db=db, principal=principal) == []
    assert build_variant_rows(db, analysis.id) == []


def test_legacy_analysis_without_normalization_manifest_keeps_annotation_fallback():
    db, principal, analysis, variant = seed()

    listed = list_variants(analysis.id, db=db, principal=principal)
    report_rows = build_variant_rows(db, analysis.id)

    assert [row["variant_id"] for row in listed] == [str(variant.id)]
    assert [row["variant_id"] for row in report_rows] == [str(variant.id)]


def test_legacy_variant_listing_deduplicates_multiple_annotation_rows():
    db, principal, analysis, variant = seed()
    db.add(Annotation(
        id=uuid4(), variant_id=variant.id, analysis_id=analysis.id,
        provider_name="second-transcript-provider", provider_version="2",
        resource_name="test", resource_version="2",
        payload={"normalized": {"gene": "BRCA1", "consequence": "splice_region_variant"}},
    ))
    db.commit()

    listed = list_variants(analysis.id, db=db, principal=principal)

    assert [row["variant_id"] for row in listed] == [str(variant.id)]


def test_completed_empty_normalization_step_does_not_enable_legacy_fallback():
    db, principal, analysis, _variant = seed()
    db.add(WorkflowStep(
        id=uuid4(), analysis_id=analysis.id, step_id="normalize", step_order=2,
        status="SUCCEEDED", attempt=1,
        metadata_json={"streaming": True, "partition_count": 0, "record_count": 0},
    ))
    db.commit()

    assert list_variants(analysis.id, db=db, principal=principal) == []
    assert build_variant_rows(db, analysis.id) == []


def test_variant_csv_rows_keep_gnomad_exome_and_genome_frequencies_distinct():
    db, _principal, analysis, variant = seed()
    resource = Resource(
        id=uuid4(), organization_id=db.get(Case, analysis.case_id).organization_id, name="gNOMAD",
        provider="gnomAD", resource_type="POPULATION", version="test-release",
        genome_build="GRCh38", access_method="API", status="APPROVED",
    )
    db.add(resource)
    db.add_all([
        PopulationObservation(
            id=uuid4(), analysis_id=analysis.id, variant_id=variant.id,
            resource_id=resource.id, population_level="GLOBAL",
            population_code="GLOBAL_EXOMES", population_label="gnomAD exomes",
            allele_count=2, allele_number=500, allele_frequency=0.004,
            availability="AVAILABLE", quality_status="PASS",
        ),
        PopulationObservation(
            id=uuid4(), analysis_id=analysis.id, variant_id=variant.id,
            resource_id=resource.id, population_level="GLOBAL",
            population_code="GLOBAL_GENOMES", population_label="gnomAD genomes",
            allele_count=0, allele_number=500, allele_frequency=0.0,
            availability="AVAILABLE", quality_status="PASS",
        ),
    ])
    db.commit()

    row = build_variant_rows(db, analysis.id)[0]
    assert row["gnomad_exomes_af"] == 0.004
    assert row["gnomad_genomes_af"] == 0.0
    # The legacy fixture's global row has an AF without its denominator.
    assert row["global_af"] is None
    whole = json.loads(b"".join(stream_json(db, analysis.id)))
    assert whole["schema_version"] == "1.1.0" and whole["variant_count"] == len(whole["variants"]) == 1


def test_variant_report_hides_stored_frequency_without_denominator():
    db, _principal, analysis, variant = seed()
    resource = Resource(
        id=uuid4(), organization_id=db.get(Case, analysis.case_id).organization_id,
        name="provider", provider="GeneBe", resource_type="POPULATION",
        version="test", genome_build="GRCh38", access_method="API", status="APPROVED",
    )
    db.add(resource)
    db.add(PopulationObservation(
        id=uuid4(), analysis_id=analysis.id, variant_id=variant.id, resource_id=resource.id,
        population_level="GLOBAL", population_code="GLOBAL_EXOMES", population_label="gnomAD exomes",
        allele_count=1, allele_number=None, allele_frequency=0.01,
        availability="AVAILABLE", quality_status="PROVIDER_DERIVED",
    ))
    db.commit()
    row = build_variant_rows(db, analysis.id)[0]
    assert row["gnomad_exomes_af"] is None


def test_variant_table_page_filters_and_pages_on_the_server():
    """Exome scale: the browser loads one filtered page, never the complete report."""
    from backend.app.infrastructure.db.models import Variant
    from backend.app.reporting.variant_report import variant_table_page

    db, _principal, analysis, first = seed()
    extra = []
    for position, gene, effect in [(1000, "TP53", "missense_variant"), (2000, "OR4F5", "intergenic_variant"),
                                   (3000, "BRCA2", "synonymous_variant")]:
        v = Variant(id=uuid4(), genome_build="GRCh38", chromosome="1", position=position, reference="A", alternate="G",
                    normalization_status="NORMALIZED", canonical_key=f"GRCh38:1:{position}:A:G", identifiers={})
        db.add(v); db.add(Annotation(id=uuid4(), variant_id=v.id, analysis_id=analysis.id, provider_name="test",
                                     provider_version="1", resource_name="test", resource_version="1",
                                     payload={"normalized": {"gene": {"symbol": gene}, "effect": effect}}))
        extra.append(v)
    db.commit()

    everything = variant_table_page(db, analysis.id, view="all", limit=2)
    assert everything["total"] == 4 and len(everything["variants"]) == 2
    assert [r["position"] for r in everything["variants"]] == [1000, 2000]          # genome order, first page
    second = variant_table_page(db, analysis.id, view="all", offset=2, limit=2)
    assert [r["position"] for r in second["variants"]] == [3000, first.position]
    coding = variant_table_page(db, analysis.id, view="coding")
    assert coding["total"] == 2                                                      # the two missense variants
    tp53 = variant_table_page(db, analysis.id, view="all", gene="tp5")
    assert tp53["total"] == 1 and tp53["variants"][0]["gene"] == "TP53"
    candidates = variant_table_page(db, analysis.id, view="candidates")
    assert {r["interpretation_scope"] for r in candidates["variants"]} == {"IN_SCOPE"}


def test_variant_table_applies_af_before_paging_and_follows_the_manifest_order():
    from backend.app.infrastructure.db.models import Variant
    from backend.app.reporting.variant_report import variant_table_page

    db, _principal, analysis, first = seed()   # first variant: global AF 0.0001
    later = Variant(id=uuid4(), genome_build="GRCh38", chromosome="2", position=5, reference="A", alternate="T",
                    normalization_status="NORMALIZED", canonical_key="GRCh38:2:5:A:T", identifiers={})
    db.add(later)
    db.add(Annotation(id=uuid4(), variant_id=later.id, analysis_id=analysis.id, provider_name="test", provider_version="1",
                      resource_name="test", resource_version="1",
                      payload={"normalized": {"gene": {"symbol": "TTN"}, "effect": "missense_variant"}}))
    resource_id = db.query(PopulationObservation).first().resource_id
    db.add(PopulationObservation(id=uuid4(), analysis_id=analysis.id, variant_id=later.id, resource_id=resource_id,
                                 population_level="GLOBAL", population_code="GLOBAL", population_label="Global",
                                 allele_count=20, allele_number=100, allele_frequency=0.2, availability="AVAILABLE"))
    # Manifest order puts the chromosome 2 variant first.
    db.add(AnalysisPartition(id=uuid4(), analysis_id=analysis.id, step_id="normalize", partition_key="0:2", ordinal=0,
                             record_start=0, record_end=2, variant_count=2, status="SUCCEEDED",
                             metadata_json={"variant_ids": [str(later.id), str(first.id)]}))
    db.commit()
    page = variant_table_page(db, analysis.id, view="all", limit=1)
    assert page["total"] == 2 and page["variants"][0]["variant_id"] == str(later.id)
    rare = variant_table_page(db, analysis.id, view="all", max_af=0.01, limit=1)
    assert rare["total"] == 1 and rare["variants"][0]["variant_id"] == str(first.id)


def test_candidate_scope_is_reused_across_pages(monkeypatch):
    import backend.app.domain.candidate_scope as scope_module
    from backend.app.reporting.variant_report import variant_table_page

    db, _principal, analysis, _first = seed()
    db.add(WorkflowStep(id=uuid4(), analysis_id=analysis.id, step_id="annotate", step_order=3, status="SUCCEEDED"))
    db.commit()
    calls = {"n": 0}
    real = scope_module.compute_candidate_scope

    def counting(*args, **kwargs):
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(scope_module, "compute_candidate_scope", counting)
    for offset in (0, 50, 100):
        variant_table_page(db, analysis.id, view="candidates", offset=offset)
    assert calls["n"] == 1


def test_variant_table_honours_a_successful_empty_manifest():
    from backend.app.reporting.variant_report import variant_table_page

    db, _principal, analysis, _variant = seed()
    db.add(WorkflowStep(id=uuid4(), analysis_id=analysis.id, step_id="normalize", step_order=2, status="SUCCEEDED",
                        metadata_json={"partition_count": 0, "streaming": True}))
    db.commit()
    page = variant_table_page(db, analysis.id, view="all")
    assert page["total"] == 0 and page["variants"] == []


@pytest.mark.parametrize("status,allowed", [("RUNNING", False), ("FAILED", False), ("CANCELLED", False), ("REQUIRES_REVIEW", True), ("SUCCEEDED", True)])
def test_a_file_with_all_variants_is_made_of_a_finished_analysis_only(status, allowed):
    from fastapi import HTTPException
    from backend.app.api.v1 import variant_reports

    db, principal, analysis, _variant = seed()
    analysis.status = status
    db.commit()
    for download in (variant_reports.download_complete_variant_csv, variant_reports.download_complete_variant_json):
        if allowed:
            assert download(analysis.id, db=db, principal=principal).status_code == 200
        else:
            with pytest.raises(HTTPException) as refused:
                download(analysis.id, db=db, principal=principal)
            assert refused.value.status_code == 409
