"""Laboratory LoF-mechanism curation drives PVS1 under the general specification."""
from types import SimpleNamespace

import pytest

from backend.app.acmg.evaluators import evaluate_pvs1
from backend.app.domain.laboratory_policy import LOF_DISEASE_MECHANISM, LaboratoryPolicyError, _validate


def test_policy_requires_basis_and_https_reference_per_gene():
    clean = _validate(LOF_DISEASE_MECHANISM, {"genes": [
        {"gene": "asxl1", "basis": "ClinGen HI score 3", "reference": "https://example.org/ASXL1"}]})
    assert clean == {"genes": [{"gene": "ASXL1", "basis": "ClinGen HI score 3", "reference": "https://example.org/ASXL1"}]}
    for bad in ({"genes": []}, {"genes": [{"gene": "X", "basis": "", "reference": "https://x"}]},
                {"genes": [{"gene": "X", "basis": "b", "reference": "http://x"}]},
                {"genes": [{"gene": "X", "basis": "b", "reference": "https://x"}, {"gene": "x", "basis": "b", "reference": "https://x"}]}):
        with pytest.raises(LaboratoryPolicyError):
            _validate(LOF_DISEASE_MECHANISM, bad)


def test_general_specification_pvs1_uses_laboratory_gene_list(monkeypatch):
    from backend.app.acmg import assessment_service

    entry = {"gene": "ASXL1", "basis": "ClinGen HI score 3", "reference": "https://example.org/ASXL1"}
    monkeypatch.setattr("backend.app.domain.laboratory_policy.lof_mechanism_entry",
                        lambda db, org, gene: entry if gene == "ASXL1" else None)
    db = SimpleNamespace(get=lambda model, key: SimpleNamespace(organization_id="org"))
    analysis = SimpleNamespace(case_id="case")
    general = SimpleNamespace(gene_scope=["*"])
    profile = assessment_service._with_laboratory_lof_mechanism(db, analysis, general, "ASXL1", {"PVS1": {}})
    variant = {"consequence": "stop_gained", "transcript": "ENST1", "transcript_selection_status": "SELECTED_MANE_SELECT",
               "nmd": {"predicted": True}}
    result = evaluate_pvs1(variant, profile=profile)
    assert (result.status, result.strength) == ("PROPOSED", "VERY_STRONG")
    assert "laboratory has established LoF" in result.reason and "ClinGen HI score 3" in result.reason
    other = assessment_service._with_laboratory_lof_mechanism(db, analysis, general, "GDF5", {"PVS1": {}})
    assert other == {"PVS1": {}}
    specific = SimpleNamespace(gene_scope=["ASXL1"])  # VCEP specifications keep their own PVS1 configuration
    assert assessment_service._with_laboratory_lof_mechanism(db, analysis, specific, "ASXL1", {"PVS1": {}}) == {"PVS1": {}}
