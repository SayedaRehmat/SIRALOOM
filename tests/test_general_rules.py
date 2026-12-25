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
