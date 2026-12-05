"""Numeric ACMG criterion parameters must be traceable to the published ClinGen text or a lab SOP."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.acmg.criterion_configuration import (
    CriterionConfigurationError,
    configure_criterion,
    numbers_in,
)

PAH_CRITERIA = {
    "BA1": {"criterion": "BA1", "strengths": ["Stand Alone"],
            "specification_text": [{"strength": "Stand Alone", "text": "Allele frequency of ≥0.015 (1.5%) in gnomAD."}]},
    "BS1": {"criterion": "BS1", "strengths": ["Strong"],
            "specification_text": [{"strength": "Strong", "text": "Allele frequency of ≥0.002 (0.2%) in gnomAD."}]},
    "PM2": {"criterion": "PM2", "strengths": ["Supporting"],
            "specification_text": [{"strength": "Supporting", "text": "PM2_Supporting: allele frequency <0.0002 (0.02%) in gnomAD."}]},
    "PS3": {"criterion": "PS3", "strengths": ["Strong"], "specification_text": []},
    "BP7": {"criterion": "BP7", "not_applicable": True},
}
LAB_AN = {"source_type": "LABORATORY_POLICY", "quote": "Population criteria require an allele number of at least 2,000.",
          "policy_reference": "SOP-VAR-012 v3"}


def _ba1(**overrides):
    kwargs = dict(
        criterion="BA1",
        parameters={"minimum_allele_frequency": 0.015, "minimum_allele_number": 2000, "population_level": "FILTERING_AF"},
        citations={"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": "Allele frequency of ≥0.015 (1.5%)"},
                   "minimum_allele_number": LAB_AN},
        reason="PAH VCEP v2.1.0 population thresholds",
        configured_by="director-1",
    )
    kwargs.update(overrides)
    return configure_criterion(PAH_CRITERIA, **kwargs)


def test_cited_thresholds_are_merged_with_provenance_and_the_import_is_kept():
    updated, record = _ba1()
    assert updated["BA1"]["minimum_allele_frequency"] == 0.015
    assert updated["BA1"]["minimum_allele_number"] == 2000
    assert updated["BA1"]["specification_text"] == PAH_CRITERIA["BA1"]["specification_text"]
    assert updated["BA1"]["laboratory_configuration"] is record
    assert record["laboratory_defined_parameters"] == ["minimum_allele_number"]
    assert record["citations"]["minimum_allele_number"]["policy_reference"] == "SOP-VAR-012 v3"
    assert "minimum_allele_frequency" not in PAH_CRITERIA["BA1"]  # input not mutated


def test_percentage_citation_supports_the_decimal_threshold():
    updated, _ = configure_criterion(
        PAH_CRITERIA, criterion="PM2",
        parameters={"max_allele_frequency": 0.0002, "minimum_allele_number": 2000, "strength": "SUPPORTING"},
        citations={"max_allele_frequency": {"source_type": "SPECIFICATION", "quote": "<0.0002 (0.02%)"},
                   "minimum_allele_number": LAB_AN},
        reason="r", configured_by="d")
    assert updated["PM2"]["max_allele_frequency"] == 0.0002


def test_threshold_not_written_in_the_quote_is_rejected():
    with pytest.raises(CriterionConfigurationError, match="does not appear in the cited specification text"):
        _ba1(parameters={"minimum_allele_frequency": 0.05, "minimum_allele_number": 2000},
             citations={"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": "Allele frequency of ≥0.015"},
                        "minimum_allele_number": LAB_AN})


def test_quote_must_be_verbatim_from_the_imported_criterion_text():
    with pytest.raises(CriterionConfigurationError, match="does not appear verbatim"):
        _ba1(citations={"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": "AF ≥ 0.015 in ExAC"},
                        "minimum_allele_number": LAB_AN})


def test_quote_from_another_criterion_is_rejected():
    with pytest.raises(CriterionConfigurationError, match="does not appear verbatim"):
        _ba1(parameters={"minimum_allele_frequency": 0.002, "minimum_allele_number": 2000},
             citations={"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": "Allele frequency of ≥0.002 (0.2%)"},
                        "minimum_allele_number": LAB_AN})


def test_every_threshold_needs_a_citation_and_policy_citations_need_an_sop():
    with pytest.raises(CriterionConfigurationError, match="minimum_allele_number needs a citation"):
        _ba1(citations={"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": "Allele frequency of ≥0.015"}})
    with pytest.raises(CriterionConfigurationError, match="policy_reference"):
        _ba1(citations={"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": "Allele frequency of ≥0.015"},
                        "minimum_allele_number": {**LAB_AN, "policy_reference": ""}})


def test_strength_must_be_approved_by_the_specification():
    with pytest.raises(CriterionConfigurationError, match="not an approved strength"):
        configure_criterion(
            PAH_CRITERIA, criterion="PM2",
            parameters={"max_allele_frequency": 0.0002, "minimum_allele_number": 2000, "strength": "MODERATE"},
            citations={"max_allele_frequency": {"source_type": "SPECIFICATION", "quote": "<0.0002 (0.02%)"},
                       "minimum_allele_number": LAB_AN},
            reason="r", configured_by="d")


@pytest.mark.parametrize(("criterion", "message"), [
    ("PS3", "has no automated evaluator"), ("BP7", "has no automated evaluator"), ("PP3", "does not define PP3")])
def test_unsupported_missing_or_inapplicable_criteria_are_rejected(criterion, message):
    with pytest.raises(CriterionConfigurationError, match=message):
        configure_criterion(PAH_CRITERIA, criterion=criterion, parameters={}, citations={}, reason="r", configured_by="d")


def test_not_applicable_criterion_is_rejected():
    criteria = {**PAH_CRITERIA, "BS1": {**PAH_CRITERIA["BS1"], "not_applicable": True}}
    with pytest.raises(CriterionConfigurationError, match="not applicable"):
        configure_criterion(criteria, criterion="BS1", parameters={}, citations={}, reason="r", configured_by="d")


def test_unknown_parameters_and_bad_values_are_rejected():
    with pytest.raises(CriterionConfigurationError, match="Unsupported BA1 parameters"):
        _ba1(parameters={"minimum_allele_frequency": 0.015, "minimum_allele_number": 2000, "max_af": 1})
    with pytest.raises(CriterionConfigurationError, match="between 0 and 1"):
        _ba1(parameters={"minimum_allele_frequency": 1.5, "minimum_allele_number": 2000})
    with pytest.raises(CriterionConfigurationError, match="positive integer"):
        _ba1(parameters={"minimum_allele_frequency": 0.015, "minimum_allele_number": 0})


def test_number_forms_in_quotes():
    assert numbers_in("≥0.015 (1.5%), at least 2,000 alleles, 5 x 10-4, 2e-4, REVEL ≥ .773") == [
        0.015, 0.015, 2000.0, 0.0005, 0.0002, 0.773]


def test_api_saves_configuration_withdraws_approval_and_audits(monkeypatch):
    from backend.app.api.v1 import clingen
    from backend.app.config import settings

    monkeypatch.setattr(settings, "deployment_mode", "self_hosted")
    row = SimpleNamespace(id=uuid4(), specification_id="GN006", version="2.1.0", criteria=dict(PAH_CRITERIA),
                          validation_status="APPROVED_FOR_AUTOMATION", validated_for_automation=True)
    audits = []

    class DB:
        def get(self, model, requested):
            return row

        def add(self, value):
            pass

        def commit(self):
            pass

    class Audit:
        def __init__(self, _db):
            pass

        def record(self, **kwargs):
            audits.append(kwargs)

    monkeypatch.setattr(clingen, "AuditService", Audit)
    principal = SimpleNamespace(user_id=uuid4(), role="lab_director")
    payload = clingen.CriterionConfigurationRequest(
        parameters={"minimum_allele_frequency": 0.015, "minimum_allele_number": 2000},
        citations={"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": "Allele frequency of ≥0.015 (1.5%)"},
                   "minimum_allele_number": LAB_AN},
        reason="PAH VCEP thresholds")
    result = clingen.configure_specification_criterion(row.id, "ba1", payload, DB(), principal)
    assert result["validated_for_automation"] is False
    assert row.validation_status == "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"
    assert row.criteria["BA1"]["minimum_allele_frequency"] == 0.015
    assert audits[0]["event_type"] == "CLINGEN_CRITERION_CONFIGURED"
    assert audits[0]["actor_id"] == str(principal.user_id)

    bad = clingen.CriterionConfigurationRequest(parameters={"minimum_allele_frequency": 0.05, "minimum_allele_number": 2000},
                                                citations=payload.citations, reason="r")
    with pytest.raises(HTTPException) as error:
        clingen.configure_specification_criterion(row.id, "BA1", bad, DB(), principal)
    assert error.value.status_code == 422


def test_api_configuration_requires_scientific_governance_role(monkeypatch):
    from backend.app.api.v1 import clingen
    from backend.app.config import settings

    monkeypatch.setattr(settings, "deployment_mode", "self_hosted")
    with pytest.raises(HTTPException) as error:
        clingen.configure_specification_criterion(
            uuid4(), "BA1", clingen.CriterionConfigurationRequest(reason="r"), object(),
            SimpleNamespace(user_id=uuid4(), role="bioinformatician"))
    assert error.value.status_code == 403


def test_strict_comparisons_follow_the_specification_text():
    from backend.app.acmg.evaluators import evaluate_ba1_bs1, evaluate_pm2

    obs = [{"observation_id": "o1", "population_level": "FILTERING_AF", "population_code": "FAF95_MAX",
            "allele_frequency": 0.00056, "allele_number": 100000, "allele_count": None, "availability": "AVAILABLE"}]
    inclusive = {"BA1": {"minimum_allele_frequency": 0.00056, "minimum_allele_number": 2000}}
    strict = {"BA1": {**inclusive["BA1"], "comparison": "GREATER_THAN"}}
    assert evaluate_ba1_bs1(obs, criterion="BA1", profile=inclusive).status == "PROPOSED"
    assert evaluate_ba1_bs1(obs, criterion="BA1", profile=strict).status == "NOT_MET"
    rare = [{**obs[0], "allele_frequency": 0.0002}]
    pm2 = {"PM2": {"max_allele_frequency": 0.0002, "minimum_allele_number": 2000}}
    assert evaluate_pm2(rare, profile=pm2).status == "PROPOSED"
    assert evaluate_pm2(rare, profile={"PM2": {**pm2["PM2"], "comparison": "LESS_THAN"}}).status == "NOT_MET"


def test_comparison_values_are_validated():
    with pytest.raises(CriterionConfigurationError, match="comparison must be one of"):
        _ba1(parameters={"minimum_allele_frequency": 0.015, "minimum_allele_number": 2000, "comparison": "LESS_THAN"})
    updated, _ = _ba1(parameters={"minimum_allele_frequency": 0.015, "minimum_allele_number": 2000, "comparison": "GREATER_THAN"})
    assert updated["BA1"]["comparison"] == "GREATER_THAN"
