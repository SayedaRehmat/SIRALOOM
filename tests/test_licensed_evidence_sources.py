"""OMIM genemap2 and HGMD Professional VCF adapters, read in their published file layouts."""
import shutil
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.adapters.evidence.hgmd import HGMDProfessionalVCFProvider, HGMDProviderError
from backend.app.adapters.evidence.omim import OMIMGeneMap2Provider, OMIMProviderError, parse_phenotypes
from backend.app.evidence.engine import EvidenceEngine

FIXTURES = Path(__file__).parent / "fixtures" / "licensed"
TABIX = shutil.which("tabix") or "/opt/bio/bin/tabix"


def _contract(provider_id, version, location, **toolchain):
    return SimpleNamespace(provider_id=provider_id, provider_version=version, access_method="LOCAL",
                           location=str(location), toolchain=toolchain)


def test_omim_phenotype_entries_parse_with_omims_own_patterns():
    entries = parse_phenotypes(
        "Breast-ovarian cancer, familial, 2, 612555 (3), Autosomal dominant; {Pancreatic cancer 2}, 613347 (3); "
        "?Endometrial cancer, familial, 608089 (3), Autosomal dominant; [Fixture trait], 999991 (1); Odd entry"
    )
    assert entries[0]["phenotype"] == "Breast-ovarian cancer, familial, 2"
    assert (entries[0]["phenotype_mim"], entries[0]["mapping_key"], entries[0]["inheritance"]) == (
        "612555", "3", ("Autosomal dominant",))
    assert (entries[1]["relationship"], entries[1]["phenotype"], entries[1]["inheritance"]) == (
        "SUSCEPTIBILITY", "Pancreatic cancer 2", ())
    assert entries[2]["relationship"] == "PROVISIONAL" and entries[2]["phenotype"] == "Endometrial cancer, familial"
    assert entries[3]["relationship"] == "NON_DISEASE"
    assert entries[4]["relationship"] == "UNPARSED"


def test_omim_genemap2_query_and_structure():
    provider = OMIMGeneMap2Provider.from_execution_contract(_contract("OMIM", "genemap2", FIXTURES / "genemap2.fixture.txt"))
    brca2 = provider.query_gene(gene="brca2")
    assert [(p.phenotype, p.phenotype_mim, p.inheritance) for p in brca2][:2] == [
        ("Breast-ovarian cancer, familial, 2", "612555", ("Autosomal dominant",)),
        ("Fanconi anemia, complementation group D1", "605724", ("Autosomal recessive",)),
    ]
    assert all(p.gene_mim == "600185" and p.source_record_id.startswith("OMIM:") for p in brca2)
    assert provider.query_gene(gene="NOTAGENE") == []
    summary = provider.structure_summary()
    assert summary["genes_with_phenotypes"] == 7 and summary["unparsed_phenotype_entries"] == 1


def test_omim_contract_and_layout_are_enforced(tmp_path):
    with pytest.raises(OMIMProviderError):
        OMIMGeneMap2Provider.validate_contract(SimpleNamespace(provider_id="OMIM", provider_version="api",
                                                               access_method="LOCAL", location="/x"))
    bad = tmp_path / "genemap2.txt"
    bad.write_text("# Chromosome\tSomething else\nchr1\tx\n")
    with pytest.raises(OMIMProviderError, match="lacks columns"):
        OMIMGeneMap2Provider(resource_path=str(bad)).query_gene(gene="X")


def test_hgmd_vcf_query_matches_exact_allele_and_decodes_fields():
    provider = HGMDProfessionalVCFProvider.from_execution_contract(_contract(
        "HGMD", "professional-vcf", FIXTURES / "hgmd_professional.fixture.vcf.gz", tabix_executable=TABIX))
    header = provider.verify_header()
    assert "CLASS" in header["declared_info"] and all(header["mapped_fields_present"].values())
    hits = provider.query_variant(chromosome="chr20", position=10640818, reference="A", alternate="C")
    assert len(hits) == 1
    hit = hits[0]
    assert (hit.accession, hit.variant_class, hit.gene, hit.phenotype, hit.rankscore) == (
        "CMFIX001", "DM", "JAG1", "Alagille syndrome", 0.91)
    assert hit.dna == "NM_000214.3:c.FIXTURE"
    questionable = provider.query_variant(chromosome="20", position=10641120, reference="A", alternate="C")[0]
    assert questionable.variant_class == "DM?" and questionable.class_meaning.startswith("Likely disease-causing")
    assert provider.query_variant(chromosome="20", position=10640818, reference="A", alternate="T") == []


def test_hgmd_header_must_declare_mapped_class_field(tmp_path):
    provider = HGMDProfessionalVCFProvider.from_execution_contract(_contract(
        "HGMD", "professional-vcf", FIXTURES / "hgmd_professional.fixture.vcf.gz",
        info_fields={"class": "VARCLASS"}, tabix_executable=TABIX))
    with pytest.raises(HGMDProviderError, match="VARCLASS"):
        provider.verify_header()
    with pytest.raises(HGMDProviderError, match="Unknown HGMD info_fields"):
        HGMDProfessionalVCFProvider.validate_contract(_contract(
            "HGMD", "professional-vcf", "/x", info_fields={"bogus": "X"}))


def test_evidence_records_are_context_only():
    engine = EvidenceEngine()
    omim = OMIMGeneMap2Provider(resource_path=str(FIXTURES / "genemap2.fixture.txt")).query_gene(gene="JAG1")
    records = engine.build_from_omim_phenotypes(
        variant_id=uuid4(), phenotypes=omim, resource_id=uuid4(), resource_name="OMIM", resource_version="2026-12-01",
        request_fingerprint="f" * 64, execution_metadata={})
    assert {r.evidence_type for r in records} == {"GENE_DISEASE"} and {r.direction for r in records} == {"NEUTRAL"}
    assert records[0].payload["disease"] == "Alagille syndrome 1" and records[0].payload["moi"] == "Autosomal dominant"
    provider = HGMDProfessionalVCFProvider(vcf_path=str(FIXTURES / "hgmd_professional.fixture.vcf.gz"),
                                           info_fields=HGMDProfessionalVCFProvider.validate_contract(_contract(
                                               "HGMD", "professional-vcf", "/x")), executable=TABIX)
    hits = provider.query_variant(chromosome="20", position=10640818, reference="A", alternate="C")
    hgmd = engine.build_from_hgmd_variants(
        variant_id=uuid4(), variants=hits, resource_id=uuid4(), resource_name="HGMD Professional",
        resource_version="2026.3", request_fingerprint="f" * 64, execution_metadata={})
    assert hgmd[0].evidence_type == "CLINICAL_DATABASE" and hgmd[0].direction == "NEUTRAL"
    assert hgmd[0].payload["interpretive_use"] == "LITERATURE_REPORTED_VARIANT_REVIEW_ONLY"
    assert "not ACMG evidence by itself" in hgmd[0].statement
