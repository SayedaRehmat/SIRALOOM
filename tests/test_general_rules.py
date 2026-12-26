"""The general rules can be approved from the page in one step, with every number traced to its publication."""
import pytest

from backend.app.acmg.criterion_configuration import CriterionConfigurationError, configure_criterion
from backend.app.acmg.general_specification import general_specification_criteria, published_configuration


def _all(**change):
    criteria = general_specification_criteria()
    for code, (parameters, citations) in published_configuration(**{"pm2_frequency": 0.0001, "pm2_allele_number": 2000, "sop_reference": "SOP-1", **change}).items():
        criteria, _ = configure_criterion(criteria, criterion=code, parameters=parameters, citations=citations, reason="published values", configured_by="u")
    return criteria


def test_every_published_number_stands_in_the_published_text():
    criteria = _all()        # configure_criterion refuses a number that is not in the quoted text
    assert criteria["BA1"]["minimum_allele_frequency"] == 0.05 and criteria["BA1"]["comparison"] == "GREATER_THAN"
    assert criteria["BA1"]["laboratory_configuration"]["laboratory_defined_parameters"] == []
    assert criteria["PM2"]["laboratory_configuration"]["laboratory_defined_parameters"] == ["max_allele_frequency", "minimum_allele_number"]
    assert [(i["strength"], i.get("minimum_score"), i.get("maximum_score")) for i in criteria["PP3"]["intervals"]] == [
        ("SUPPORTING", 0.644, 0.773), ("MODERATE", 0.773, 0.932), ("STRONG", 0.932, None)]
    assert [(i["strength"], i.get("minimum_score"), i.get("maximum_score")) for i in criteria["BP4"]["intervals"]] == [
        ("VERY_STRONG", None, 0.003), ("STRONG", 0.003, 0.016), ("MODERATE", 0.016, 0.183), ("SUPPORTING", 0.183, 0.29)]


@pytest.mark.parametrize("frequency", [0.0001, 0.00002, 0.0000125, 0.001, 0])
def test_the_laboratorys_own_pm2_limit_is_kept_exactly(frequency):
    pm2 = _all(pm2_frequency=frequency)["PM2"]
    assert pm2["max_allele_frequency"] == frequency and pm2["laboratory_configuration"]["citations"]["max_allele_frequency"]["policy_reference"] == "SOP-1"


def test_an_sop_is_needed_for_the_laboratorys_number():
    with pytest.raises(CriterionConfigurationError, match="SOP"):
        _all(sop_reference="")


def test_the_approved_rules_can_be_put_in_use_with_the_folders_of_the_package(monkeypatch):
    """The package allows only /data/references; the file with the approved rule sets is made by SIRALOOM elsewhere."""
    from pathlib import Path

    from backend.app.config import settings
    from backend.app.domain.resource_staging import local_staging_source_allowed as allowed

    monkeypatch.setattr(settings, "resource_staging_local_source_roots", "/data/references")
    monkeypatch.setattr(settings, "resource_cache_root", "/data/siraloom/resource-cache")
    own = "/data/siraloom/resource-cache/org-1"
    ask = lambda path, kind="ACMG_SPECIFICATION", org="org-1", to="/x": allowed(Path(path), destination=to, resource_type=kind, organization_id=org)  # noqa: E731
    assert ask(f"{own}/data-source-setup/clingen-cspec-registry-snapshot.json") and ask("/data/references/hpo/hp.obo")
    assert not ask(f"{own}/VEP/x.tar.gz") and not ask("/data/siraloom/resource-cache/org-2/data-source-setup/x.json") and not ask("/etc/passwd")
    assert ask(f"{own}/ref.fa", "REFERENCE_PACKAGE", to=f"{own}/ref.fa") and not ask(f"{own}/other.fa", "REFERENCE_PACKAGE", to=f"{own}/ref.fa")
    assert not ask(f"{own}/data-source-setup/../../../secret", org="org-1")


def test_alphamissense_has_its_own_published_limits_and_is_read_by_the_evaluator():
    """The free download brings AlphaMissense and not REVEL; with REVEL's rule PP3 and BP4 were never applied (N241)."""
    from types import SimpleNamespace

    from backend.app.acmg.evaluators import evaluate_pp3_bp4
    from backend.app.domain.settings_consistency import check_specifications

    rules = _all(predictor="AlphaMissense")
    # Bergquist et al. 2025, Table 1; the 3-point intervals belong to Moderate in the guideline in force.
    assert [(i["strength"], i.get("minimum_score"), i.get("maximum_score")) for i in rules["PP3"]["intervals"]] == [
        ("SUPPORTING", 0.792, 0.906), ("MODERATE", 0.906, 0.99), ("STRONG", 0.99, None)]
    assert [(i["strength"], i.get("minimum_score"), i.get("maximum_score")) for i in rules["BP4"]["intervals"]] == [
        ("MODERATE", None, 0.099), ("SUPPORTING", 0.099, 0.169)]
    spec = SimpleNamespace(specification_id="G", version="1", criteria=rules)
    missing = lambda installed: {i["where"] for i in check_specifications([spec], installed, True) if i["code"] == "PREDICTOR_NOT_INSTALLED"}  # noqa: E731
    assert "G 1 PP3" not in missing({"AlphaMissense"}) and {"G 1 PP3", "G 1 BP4"} <= missing({"REVEL"})
    for score, criterion, strength in ((0.7915, "PP3", None), (0.85, "PP3", "SUPPORTING"), (0.98, "PP3", "MODERATE"), (0.995, "PP3", "STRONG"),
                                       (0.05, "BP4", "MODERATE"), (0.15, "BP4", "SUPPORTING"), (0.17, "BP4", None)):
        result = evaluate_pp3_bp4({"alphamissense": score}, profile=rules, criterion=criterion)
        assert (result.applicable, result.strength if result.applicable else None) == (strength is not None, strength), (score, result)
