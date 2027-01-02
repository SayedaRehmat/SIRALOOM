"""Long file names (N443) and settings with values of a wrong kind (N444)."""
import pytest
from fastapi import HTTPException

from backend.app.api.v1.artifacts import _safe_filename
from backend.app.domain.laboratory_policy import LaboratoryPolicyError, _validate

GENE = {"gene": "ASXL1", "basis": "b", "reference": "https://x"}


def test_a_name_that_no_disk_can_hold_is_refused_with_the_reason():
    assert _safe_filename("../../etc/" + "x" * 176 + ".vcf") == "x" * 176 + ".vcf"
    for name in ("x" * 245 + ".vcf", "م" * 140 + ".vcf"):       # said "storage is unavailable", or "internal server error"
        with pytest.raises(HTTPException) as caught:
            _safe_filename(name)
        assert caught.value.status_code == 400 and "too long" in caught.value.detail


@pytest.mark.parametrize("key,value", [
    ("LOF_DISEASE_MECHANISM", {"genes": ["ASXL1"]}), ("LOF_DISEASE_MECHANISM", {"genes": [{**GENE, "basis": {"a": 1}}]}),
    ("GENE_LEVEL_CRITERIA", {"genes": [{**GENE, "criteria": ["PM1"], "pm1_regions": ["1-9"]}]}), ("ORDER_TEST_CODES", {"codes": ["WES"]}),
    ("ORDER_TEST_CODES", {"codes": [{"code": "WES", "resource_profile_id": "NO_SUCH_PROFILE"}]}),
    ("CALLER_PIPELINES", {"pipelines": [7]}), ("CANDIDATE_SCOPE", {"mode": "CLINICAL_CANDIDATES", "max_population_frequency": True})])
def test_a_setting_of_a_wrong_kind_is_refused_with_the_reason(key, value):
    with pytest.raises(LaboratoryPolicyError):
        _validate(key, value)
    assert _validate("LOF_DISEASE_MECHANISM", {"genes": [GENE]})["genes"][0]["gene"] == "ASXL1"


def test_a_case_needs_an_identifier_that_can_be_seen():
    from pydantic import ValidationError

    from backend.app.api.v1.acmg import ACMGAutoAssessRequest
    from backend.app.domain.schemas import CaseCreate

    for model, field in ((CaseCreate, "case_identifier"), (ACMGAutoAssessRequest, "gene")):
        with pytest.raises(ValidationError):
            model(**{field: "  "})
        assert getattr(model(**{field: "A 1"}), field) == "A 1"
