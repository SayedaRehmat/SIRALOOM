from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.application.triage import TriageRequest, consequence_impact, triage_rows


def row(gene, consequence, chrom="chr1", clinvar="", classification="NOT_ASSESSED"):
    return {"variant_id": str(uuid4()), "gene": gene, "consequence": consequence, "chromosome": chrom,
            "clinvar_significance": clinvar, "classification": classification}


def pop(af, code="FAF95_MAX"):
    return {code: SimpleNamespace(allele_frequency=af, availability="AVAILABLE")}


def test_vep_impact_categories():
    assert consequence_impact("stop_gained") == "HIGH"
    assert consequence_impact("missense_variant&splice_region_variant") == "MODERATE"
    assert consequence_impact("synonymous_variant") == "LOW"
    assert consequence_impact("intron_variant") == "MODIFIER"


def _run(rows, freqs, zygosities, **kw):
    populations = {r["variant_id"]: f for r, f in zip(rows, freqs)}
    calls = {r["variant_id"]: {"zygosity": z} for r, z in zip(rows, zygosities)}
    from uuid import UUID
    return triage_rows(rows, {UUID(k): v for k, v in populations.items()}, {UUID(k): v for k, v in calls.items()}, TriageRequest(**kw))


def test_dominant_tiers_with_panel_and_frequency():
    rows = [row("SCN1A", "frameshift_variant"), row("SCN1A", "missense_variant"), row("TTN", "missense_variant"),
            row("SCN1A", "missense_variant"), row("SCN1A", "synonymous_variant")]
    result = _run(rows, [pop(None), pop(1e-6), pop(1e-6), pop(0.02), pop(1e-6)],
                  ["HETEROZYGOUS"] * 5, inheritance_model="AUTOSOMAL_DOMINANT", panel_genes=frozenset({"SCN1A"}))
    tiers = [(v["gene"], v["consequence"], v["tier"]) for v in result["variants"]]
    assert tiers == [("SCN1A", "frameshift_variant", "TIER_1"), ("SCN1A", "missense_variant", "TIER_2"), ("TTN", "missense_variant", "TIER_3")]
    assert result["tier_counts"] == {"TIER_1": 1, "TIER_2": 1, "TIER_3": 1}


def test_recessive_requires_homozygous_or_two_hets_in_gene():
    rows = [row("CFTR", "frameshift_variant"), row("CFTR", "missense_variant"), row("PAH", "missense_variant"), row("GJB2", "stop_gained")]
    result = _run(rows, [pop(1e-4)] * 4, ["HETEROZYGOUS", "HETEROZYGOUS", "HETEROZYGOUS", "HOMOZYGOUS"],
                  inheritance_model="AUTOSOMAL_RECESSIVE")
    genes = sorted(v["gene"] for v in result["variants"])
    assert genes == ["CFTR", "CFTR", "GJB2"]
    assert any("compound heterozygote" in r for v in result["variants"] if v["gene"] == "CFTR" for r in v["tier_reasons"])


def test_known_pathogenic_is_kept_even_if_common_and_tier1():
    rows = [row("HFE", "missense_variant", clinvar="Pathogenic")]
    result = _run(rows, [pop(0.05)], ["HOMOZYGOUS"], inheritance_model="ANY")
    assert result["variants"][0]["tier"] == "TIER_1"


def test_invalid_model_rejected():
    with pytest.raises(ValueError):
        TriageRequest(inheritance_model="MITOCHONDRIAL")


def test_exomiser_score_orders_within_tier():
    from uuid import UUID
    rows = [row("GENEA", "missense_variant"), row("GENEB", "missense_variant")]
    populations = {UUID(r["variant_id"]): pop(1e-6) for r in rows}
    calls = {UUID(r["variant_id"]): {"zygosity": "HETEROZYGOUS"} for r in rows}
    scores = {"GENEB": {"rank": 1, "phenotype_score": 0.9, "combined_score": 0.95}, "GENEA": {"rank": 2, "phenotype_score": 0.1, "combined_score": 0.2}}
    result = triage_rows(rows, populations, calls, TriageRequest(), scores, {"exomiser_version": "15.1.0"})
    assert [v["gene"] for v in result["variants"]] == ["GENEB", "GENEA"]
    assert result["variants"][0]["phenotype_rank"] == 1
    assert result["phenotype_prioritisation"]["exomiser_version"] == "15.1.0"
