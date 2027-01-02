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


# Texts copied from the released rule sets GN095 (MYBPC3), GN120 (RPE65), GN009 (TP53), GN088 (RMRP), GN115 (MLH1).
MYBPC3_PM2 = ("the most frequent pathogenic variant accounts for no more than 2% of cases (e.g., has an allele frequency of "
              "≤0.02 in cases based on the upper bound of 95% CI), and the penetrance is at least 50%.\n\nA threshold of "
              "**≤0.00004** in the subpopulation with the highest frequency when using the upper bound of the 95% CI activates "
              "this rule.\n\nnot observed more than once (≤1 allele) in gnomAD v.2.1.1")


def _values(criterion, text, strength="Strong"):
    proposal = propose_for_criterion(criterion, _entry(text, strengths=(strength,)))
    return [o["parameters"].get("max_allele_frequency") or o["parameters"].get("minimum_allele_frequency") for o in proposal["options"]]


def test_a_rule_about_the_upper_end_of_the_interval_stays_with_the_reviewer():
    """gnomAD publishes the lower end: PM2 would be met for variants the cardiomyopathy panel calls too frequent."""
    p = propose_for_criterion("PM2", _entry(MYBPC3_PM2))
    assert p["status"] == "NOT_A_FREQUENCY" and "upper end" in p["note"]


def test_frequencies_among_patients_and_version_numbers_are_no_cutoffs():
    assert _values("PM2", MYBPC3_PM2.replace("upper bound", "frequency"), "Supporting") == [0.00004]
    assert _values("BA1", "gnomAD popmax filtering allele frequency >0.00400\n\n*   Genetic heterogeneity: 0.04 (based on "
                          "the contribution to the cohort)", "Stand Alone") == [0.004]
    assert _values("BA1", "Grpmax filtering allele frequency greater than or equal to 0.006 in gnomAD v4.1.1 or the newest.", "Stand Alone") == [0.006]


def test_bs1_begins_at_the_lower_end_of_a_range():
    assert _values("BS1", "Allele frequency of between 8x10<sup>-3</sup> and 8x10<sup>-4</sup>") == [0.0008]
    assert _values("BS1", "FAF ≥ 0.0001 and \\< 0.001 (0.01-0.1%) and variant is excluded as founder variant.") == [0.0001]
    # two rules for two modes of inheritance are still a choice
    assert _values("BS1", "MAF of ≥0.003 (0.3%) for autosomal recessive;\nMAF of ≥0.0002 (0.02%) for autosomal dominant.") == [0.003, 0.0002]


def test_the_number_of_another_rule_is_not_offered():
    assert _values("BS1", "FAF greater than or equal to 0.000316 in gnomAD v4.1.0.\n\nThe BS1 threshold was derived by decreasing "
                          "the BA1 cutoff (greater than or equal to 0.00316) by one order of magnitude.") == [0.000316]


def _two_versions(tmp_path, monkeypatch, criteria):
    from types import SimpleNamespace
    from uuid import uuid4

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.api.v1 import clingen
    from backend.app.application import data_source_setup
    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import ClinGenSpecification

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'v.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    rows = [ClinGenSpecification(
        id=uuid4(), specification_id="GN125", version=version, provider="ClinGen", framework="ACMG/AMP", gene_scope=["BMPR2"],
        disease_scope=[], criteria=criteria, validated_for_automation=status == "APPROVED_FOR_AUTOMATION", validation_status=status)
        for version, status in (("1.0.0", "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"), ("2.0.0", "APPROVED_FOR_AUTOMATION"))]
    db.add_all(rows)
    db.commit()
    monkeypatch.setattr(clingen, "scientific_governance_roles", lambda: frozenset({"lab_director"}))
    monkeypatch.setattr(data_source_setup, "put_rules_in_use", lambda *a, **k: False)
    principal = SimpleNamespace(role="lab_director", organization_id=uuid4(), user_id=uuid4())

    def accept(row, *names):
        return clingen.accept_cutoff_proposals(clingen.CutoffAcceptRequest(
            items=[clingen.CutoffAcceptance(specification_id=row.id, criterion=n) for n in names], policy_reference="SOP-1",
            reason="Compared with the published text", validation_reference="SOP-2"), db, principal)
    return db, rows, accept


def test_an_older_version_is_not_approved_beside_the_newer_one(tmp_path, monkeypatch):
    db, (old, new), accept = _two_versions(tmp_path, monkeypatch, {"PM2": {**_entry(BMPR2_PM2), "criterion": "PM2"}})
    out = accept(old, "PM2")
    assert out["reapproved"] == [] and out["results"][-1]["status"] == "REAPPROVAL_REFUSED"
    db.refresh(old)
    assert not old.validated_for_automation and new.validated_for_automation
    assert accept(new, "PM2")["reapproved"] == [str(new.id)]
    db.refresh(old)
    assert old.validation_status == "SUPERSEDED"      # it no longer waits for an approval, nor appears in the list


def test_cutoffs_that_contradict_each_other_are_refused(tmp_path, monkeypatch):
    db, (_old, new), accept = _two_versions(tmp_path, monkeypatch, {
        "PM2": {**_entry("Allele frequency of \\<0.02 in gnomAD."), "criterion": "PM2"},
        "BA1": {**_entry("Allele frequency is ≥0.001 in gnomAD.", strengths=("Stand Alone",)), "criterion": "BA1"}})
    out = accept(new, "BA1", "PM2")
    assert [r["status"] for r in out["results"]] == ["CONFIGURED", "REJECTED"] and "rare and too common" in out["results"][1]["detail"]
