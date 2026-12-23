"""PP2, BP1 and BS2 from the laboratory's gene-level curation (GENE_LEVEL_CRITERIA)."""
import pytest

from backend.app.acmg.evaluators import evaluate_bs2, evaluate_pp2_bp1
from backend.app.acmg.general_specification import general_specification_criteria
from backend.app.domain.laboratory_policy import LaboratoryPolicyError, _validate

REF = "https://search.clinicalgenome.org/kb/genes/HGNC:7577"
MISSENSE = {"consequence": "missense_variant"}


def test_policy_validates_gene_entries():
    clean = _validate("GENE_LEVEL_CRITERIA", {"genes": [
        {"gene": "myh7", "criteria": ["pp2"], "basis": "ClinGen VCEP", "reference": REF},
        {"gene": "CFTR", "criteria": ["BS2"], "inheritance": "ar", "minimum_observations": 2,
         "basis": "Early-onset, fully penetrant", "reference": REF}]})
    assert clean["genes"][0] == {"gene": "MYH7", "criteria": ["PP2"], "basis": "ClinGen VCEP", "reference": REF}
    assert clean["genes"][1]["inheritance"] == "AR" and clean["genes"][1]["minimum_observations"] == 2


@pytest.mark.parametrize("entry", [
    {"gene": "MYH7", "criteria": ["PP2", "BP1"], "basis": "b", "reference": REF},
    {"gene": "MYH7", "criteria": ["PS3"], "basis": "b", "reference": REF},
    {"gene": "MYH7", "criteria": ["BS2"], "basis": "b", "reference": REF},
    {"gene": "MYH7", "criteria": ["BS2"], "inheritance": "XL", "minimum_observations": 1, "basis": "b", "reference": REF},
    {"gene": "MYH7", "criteria": ["PP2"], "basis": "b", "reference": "http://insecure"},
])
def test_policy_rejects_invalid_entries(entry):
    with pytest.raises(LaboratoryPolicyError):
        _validate("GENE_LEVEL_CRITERIA", {"genes": [entry]})


def test_pp2_proposed_only_for_curated_gene():
    curated = {"gene": "MYH7", "criteria": ["PP2"], "basis": "b", "reference": REF}
    assert evaluate_pp2_bp1(MISSENSE, curated, criterion="PP2").status == "PROPOSED"
    assert evaluate_pp2_bp1(MISSENSE, None, criterion="PP2").status == "REQUIRES_REVIEW"
    assert evaluate_pp2_bp1(MISSENSE, curated, criterion="BP1").status == "REQUIRES_REVIEW"
    assert evaluate_pp2_bp1({"consequence": "stop_gained"}, curated, criterion="PP2").status == "NOT_MET"


def test_bp1_is_benign_supporting():
    result = evaluate_pp2_bp1(MISSENSE, {"gene": "BRCA1", "criteria": ["BP1"], "basis": "b", "reference": REF},
                              criterion="BP1")
    assert (result.status, result.strength, result.direction) == ("PROPOSED", "SUPPORTING", "BENIGN")


def _global(ac, hom, an=1_400_000):
    return [{"observation_id": "obs-1", "population_level": "GLOBAL", "availability": "AVAILABLE",
             "allele_count": ac, "homozygote_count": hom, "allele_number": an}]


def test_bs2_recessive_counts_homozygotes():
    entry = {"gene": "CFTR", "criteria": ["BS2"], "inheritance": "AR", "minimum_observations": 2,
             "basis": "b", "reference": REF}
    proposed = evaluate_bs2(_global(40, 3), entry)
    assert proposed.status == "PROPOSED" and proposed.strength == "STRONG" and proposed.evidence_ids == ("obs-1",)
    assert evaluate_bs2(_global(40, 1), entry).status == "NOT_MET"
    assert evaluate_bs2(_global(0, None), entry).status == "NOT_MET"


def test_bs2_dominant_counts_heterozygotes():
    entry = {"gene": "MYH7", "criteria": ["BS2"], "inheritance": "AD", "minimum_observations": 5,
             "basis": "b", "reference": REF}
    assert evaluate_bs2(_global(9, 2), entry).status == "PROPOSED"   # 5 heterozygotes
    assert evaluate_bs2(_global(7, 2), entry).status == "NOT_MET"    # 3 heterozygotes


def test_bs2_needs_curation_and_data():
    assert evaluate_bs2(_global(40, 3), None).status == "REQUIRES_REVIEW"
    entry = {"gene": "MYH7", "criteria": ["BS2"], "inheritance": "AR", "minimum_observations": 1, "basis": "b",
             "reference": REF}
    assert evaluate_bs2([], entry).status == "REQUIRES_REVIEW"


def test_general_specification_lists_gene_level_criteria_with_text():
    criteria = general_specification_criteria()
    for code in ("PP2", "BP1", "BS2", "PM1"):
        assert criteria[code]["specification_text"] and "assessment" not in criteria[code]


def test_pm1_inside_curated_region():
    from backend.app.acmg.evaluators import evaluate_pm1
    entry = {"gene": "GDF5", "criteria": ["PM1"], "basis": "b", "reference": REF,
             "pm1_regions": [{"start": 400, "end": 501, "label": "TGF-beta domain"}]}
    inside = {"consequence": "missense_variant", "protein": {"position": 472, "protein_change": "p.Ser472Tyr"}}
    outside = {"consequence": "missense_variant", "protein": {"position": 12, "protein_change": "p.Ala12Val"}}
    assert evaluate_pm1(inside, entry).status == "PROPOSED" and evaluate_pm1(inside, entry).strength == "MODERATE"
    assert evaluate_pm1(outside, entry).status == "NOT_MET"
    assert evaluate_pm1(inside, None).status == "REQUIRES_REVIEW"
    assert evaluate_pm1({"consequence": "missense_variant"}, entry).status == "REQUIRES_REVIEW"
    assert evaluate_pm1({"consequence": "stop_gained"}, entry).status == "NOT_MET"


def test_pm1_policy_requires_regions():
    with pytest.raises(LaboratoryPolicyError):
        _validate("GENE_LEVEL_CRITERIA", {"genes": [{"gene": "MYH7", "criteria": ["PM1"], "basis": "b", "reference": REF}]})
    with pytest.raises(LaboratoryPolicyError):
        _validate("GENE_LEVEL_CRITERIA", {"genes": [{"gene": "MYH7", "criteria": ["PM1"], "basis": "b", "reference": REF,
                                                     "pm1_regions": [{"start": 10, "end": 5, "label": "d"}]}]})
