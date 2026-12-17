"""Draft cut-offs from ClinGen CSpec text: proposed with their sentence, never applied without the strict check."""
from backend.app.acmg.cutoff_proposals import propose_for_criterion, proposals_for_specification


def _entry(*texts, strengths=("Supporting",)):
    return {"criterion": "X", "strengths": list(strengths),
            "specification_text": [{"text": t} for t in texts]}


# Texts copied from imported ClinGen CSpec specifications (GN125 BMPR2, GN092 BRCA1, GN147 ACTA1, GN135 ACVRL1).
BMPR2_PM2 = ("Present at \\<0.01% among gnomAD controls, using the subpopulation with the highest frequency and at "
             "least 1,000 allele counts. Caveat: Population data for indels may be poorly called by next generation sequencing.")
BRCA1_BA1 = ("Filter allele frequency (FAF) is above 0.1% (FAF > 0.001) in gnomAD v2.1 (non-cancer, exome only subset) "
             "and/or gnomAD v3.1 (non-cancer), non-founder population(s). See Appendix G for details.")
ACTA1_PM2 = ("PM2\\_Supporting may be applied if the minor allele frequency in population databases of at least 2000 "
             "alleles is\xa0\n\nabsent (1 allele allowed) for autosomal dominant")
ACVRL1_PM2 = "\\<6 total alleles in gnomAD or \\<0.00004 (0.004%) in gnomAD subpopulations."
ANO5_BS1 = ("Apply if the variant Grpmax FAF (the lower bound of the 95% confidence interval of the maximum credible "
            "genetic ancestry group allele frequency) is >0.001.")


def test_single_cutoff_with_cited_allele_number():
    p = propose_for_criterion("PM2", _entry(BMPR2_PM2))
    assert p["status"] == "PROPOSED"
    option = p["options"][0]
    assert option["parameters"] == {"max_allele_frequency": 0.0001, "minimum_allele_number": 1000,
                                    "population_level": "GROUP_MAXIMUM", "comparison": "LESS_THAN", "strength": "SUPPORTING"}
    assert option["citations"]["minimum_allele_number"]["source_type"] == "SPECIFICATION"


def test_percent_and_decimal_of_one_value_are_one_cutoff_and_faf_is_recognised():
    p = propose_for_criterion("BA1", _entry(BRCA1_BA1, strengths=("Stand Alone",)))
    assert p["status"] == "PROPOSED"
    params = p["options"][0]["parameters"]
    assert params["minimum_allele_frequency"] == 0.001 and params["population_level"] == "FILTERING_AF"
    assert params["comparison"] == "GREATER_THAN" and params["minimum_allele_number"] == 2000
    assert any("laboratory-policy" in n for n in p["options"][0]["notes"])


def test_absence_rules_are_not_turned_into_frequencies():
    assert propose_for_criterion("PM2", _entry(ACTA1_PM2))["status"] == "NOT_A_FREQUENCY"


def test_confidence_level_is_not_a_cutoff():
    p = propose_for_criterion("BS1", _entry(ANO5_BS1, strengths=("Strong",)))
    assert p["status"] == "PROPOSED" and p["options"][0]["parameters"]["minimum_allele_frequency"] == 0.001


def test_count_alternative_is_flagged():
    p = propose_for_criterion("PM2", _entry(ACVRL1_PM2))
    assert p["options"][0]["parameters"]["max_allele_frequency"] == 0.00004
    assert any("allele counts" in n for n in p["options"][0]["notes"])


def test_proposals_pass_the_strict_citation_check_or_say_why():
    criteria = {"PM2": {**_entry(BMPR2_PM2), "criterion": "PM2"},
                "BA1": {**_entry(BRCA1_BA1, strengths=("Stand Alone",)), "criterion": "BA1"}}
    proposals = {p["criterion"]: p for p in proposals_for_specification(criteria)}
    assert proposals["PM2"]["options"][0]["check"] is None
    # the laboratory-defined allele number needs an SOP: the dry run reports it, it is not silently accepted
    assert proposals["BA1"]["options"][0]["check"] is None


def test_configured_and_not_applicable_are_left_alone():
    assert propose_for_criterion("BA1", {"laboratory_configuration": {"x": 1}})["status"] == "ALREADY_CONFIGURED"
    assert propose_for_criterion("BA1", {"not_applicable": True})["status"] == "NOT_APPLICABLE"


def test_director_accepts_a_batch_and_specification_is_reapproved(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.api.v1 import clingen
    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import AuditEvent, ClinGenSpecification

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'c.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    spec = ClinGenSpecification(
        id=uuid4(), specification_id="GN125", version="1.1.0", provider="ClinGen", framework="ACMG/AMP",
        gene_scope=["BMPR2"], disease_scope=[], validated_for_automation=True, validation_status="APPROVED_FOR_AUTOMATION",
        criteria={"PM2": {**_entry(BMPR2_PM2), "criterion": "PM2"},
                  "BA1": {**_entry(BRCA1_BA1, strengths=("Stand Alone",)), "criterion": "BA1"}})
    db.add(spec)
    db.commit()
    monkeypatch.setattr(clingen, "scientific_governance_roles", lambda: frozenset({"lab_director"}))
    principal = SimpleNamespace(role="lab_director", organization_id=uuid4(), user_id=uuid4())

    listing = clingen.cutoff_proposals(db, principal)["specifications"][0]
    assert {p["criterion"]: p["status"] for p in listing["proposals"]} == {"PM2": "PROPOSED", "BA1": "PROPOSED"}

    request = clingen.CutoffAcceptRequest(
        items=[clingen.CutoffAcceptance(specification_id=spec.id, criterion="PM2"),
               clingen.CutoffAcceptance(specification_id=spec.id, criterion="BA1")],
        reason="Reviewed every proposed cut-off against the published specification text",
        validation_reference="SOP-ACMG-007")
    out = clingen.accept_cutoff_proposals(request, db, principal)
    # BA1's minimum allele number is laboratory-defined: without an SOP reference it is refused, not guessed
    assert {r["criterion"]: r["status"] for r in out["results"]} == {"PM2": "CONFIGURED", "BA1": "REJECTED"}
    db.refresh(spec)
    assert spec.validation_status == "APPROVED_FOR_AUTOMATION" and spec.criteria["PM2"]["max_allele_frequency"] == 0.0001

    request.items = [clingen.CutoffAcceptance(specification_id=spec.id, criterion="BA1")]
    request.policy_reference = "SOP-POP-002"
    out = clingen.accept_cutoff_proposals(request, db, principal)
    assert out["configured"] == 1
    db.refresh(spec)
    assert spec.criteria["BA1"]["laboratory_configuration"]["laboratory_defined_parameters"] == ["minimum_allele_number"]
    assert db.query(AuditEvent).filter(AuditEvent.event_type == "CLINGEN_CRITERION_CONFIGURED").count() == 2
    db.close()
    engine.dispose()
