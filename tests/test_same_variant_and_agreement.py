"""A new class for a variant reaches other patients; how often the laboratory agreed; facts for the draft (N320 to N322)."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, true
from sqlalchemy.orm import Session

from backend.app.application.agreement import laboratory_agreement, outcome
from backend.app.infrastructure.db.models import (
    ACMGAssessment, Analysis, Annotation, Case, Classification, Notification, ReanalysisCandidate, ReanalysisChangeEvent, Variant,
)
from backend.app.review.draft_facts import draft_facts
from backend.app.review.same_variant import tell_other_patients


@pytest.fixture
def lab(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (Case, Analysis, Variant, Annotation, Classification, ACMGAssessment, ReanalysisChangeEvent, ReanalysisCandidate, Notification):
        model.__table__.create(engine)
    db, organization, user = Session(engine), uuid4(), uuid4()
    monkeypatch.setattr("backend.app.domain.case_change.case_read_recipient_user_ids", lambda *_a, **_k: {user})
    variant = Variant(id=uuid4(), genome_build="GRCh38", chromosome="20", position=5, reference="C", alternate="T", normalization_status="NORMALIZED", canonical_key="GRCh38:20:5:C:T")
    db.add(variant)

    def case(result=None, *, status="SUCCEEDED", known=False, dosage=1, org=organization):
        c = Case(id=uuid4(), organization_id=org, case_identifier=str(uuid4()), clinical_context={}, status="OPEN", created_by=user)
        a = Analysis(id=uuid4(), case_id=c.id, analysis_type="V", workflow_id="w", workflow_version="1", analysis_version=1, status=status, configuration={}, reference_build="GRCh38")
        db.add_all([c, a, Annotation(id=uuid4(), variant_id=variant.id, analysis_id=a.id, provider_name="VEP", provider_version="1", payload={"normalized": {"gene_symbol": "ASXL1"}},
                                     scope_facts={"clinvar_known_disease": True} if known else {}, sample_call={"selected_alt_dosage": dosage})])
        if result:
            db.add(Classification(id=uuid4(), variant_id=variant.id, analysis_id=a.id, version=1, framework_name="ACMG", framework_version="1", result=result, specification_provider="x",
                                  specification_id="x", specification_version="1", criterion_ids=[], metadata_json={}, state="FINAL", review_status="APPROVED", review_version=1))
        db.commit()
        return a

    def waiting(analysis):
        return [(r.reason, r.changes[0]["old"], r.changes[0]["new"]) for r in db.scalars(select(ReanalysisCandidate).where(
            ReanalysisCandidate.parent_analysis_id == analysis.id, ReanalysisCandidate.status == "PENDING"))]
    yield SimpleNamespace(db=db, variant=variant, case=case, waiting=waiting, organization=organization)
    db.close()


def test_only_finished_cases_with_another_meaning_are_told(lab):
    source = lab.case("PATHOGENIC", status="REQUIRES_REVIEW")
    vus, same, none, known, relative, running, other_lab = (
        lab.case("VUS"), lab.case("LIKELY_PATHOGENIC"), lab.case(), lab.case(known=True), lab.case("VUS", dosage=0), lab.case("VUS", status="RUNNING"), lab.case("VUS", org=uuid4()))
    assert tell_other_patients(lab.db, analysis=source, variant=lab.variant, result="PATHOGENIC") == 2
    lab.db.commit()
    assert lab.waiting(vus) == [("Your laboratory now classifies ASXL1 20:5 as Pathogenic. In this case it was approved as VUS.", "VUS", "PATHOGENIC")]
    assert lab.waiting(none) == [("Your laboratory now classifies ASXL1 20:5 as Pathogenic. In this case it has no class.", None, "PATHOGENIC")]
    assert not any(lab.waiting(a) for a in (source, same, known, relative, running, other_lab))
    from backend.app.reporting.arabic import translate
    assert all(translate(lab.waiting(a)[0][0]) != lab.waiting(a)[0][0] for a in (vus, none))

    assert tell_other_patients(lab.db, analysis=source, variant=lab.variant, result="VUS") == 1       # the class was changed again
    lab.db.commit()
    assert lab.waiting(vus) == [] == lab.waiting(none) and lab.waiting(same)[0][1:] == ("LIKELY_PATHOGENIC", "VUS")
    tell_other_patients(lab.db, analysis=source, variant=lab.variant, result="PATHOGENIC")            # and back: one entry, not two
    lab.db.commit()
    assert len(lab.waiting(vus)) == 1 and lab.waiting(same) == []


@pytest.mark.parametrize("state, automated, final, expected", [
    ("ACCEPTED", "STRONG", "STRONG", "same"), ("MODIFIED", "STRONG", "MODERATE", "other_strength"), ("REJECTED", "STRONG", None, "rejected"), ("PROPOSED", "STRONG", None, "not_looked_at"),
    ("ACCEPTED", None, "MODERATE", "added"), ("REQUIRES_REVIEW", None, None, None)])
def test_what_a_person_did_with_a_proposal(state, automated, final, expected):
    assert outcome(state, {"status": "PROPOSED" if automated else "REQUIRES_REVIEW", "strength": automated}, {"strength": final} if final else None) == expected


def test_agreement_counts_the_newest_analysis_and_only_approved_classes(lab):
    a, _open = lab.case("PATHOGENIC"), lab.case()
    for criterion, state, strength in (("PVS1", "ACCEPTED", "VERY_STRONG"), ("PM2", "PROPOSED", "SUPPORTING"), ("PS2", "ACCEPTED", None)):
        lab.db.add(ACMGAssessment(id=uuid4(), analysis_id=a.id, variant_id=lab.variant.id, criterion=criterion, state=state, framework_name="ACMG", framework_version="1",
                                  automated_assessment={"status": "PROPOSED" if strength else "REQUIRES_REVIEW", "strength": strength}, final_assessment={"strength": strength or "MODERATE"}))
    lab.db.commit()
    found = laboratory_agreement(lab.db, lab.organization, true())
    assert (found["cases"], found["variants"], found["classes"]) == (1, 1, {"SAME": 0, "SAME_SIDE": 1, "DIFFERENT": 0, "OPPOSITE": 0})
    assert {r["criterion"]: [k for k, v in r.items() if v == 1] for r in found["criteria"]} == {"PVS1": ["same"], "PM2": ["not_looked_at"], "PS2": ["added"]}


def test_draft_holds_stored_facts_only():
    seen = lambda level, af, status="AVAILABLE": SimpleNamespace(population_level=level, allele_frequency=af, availability=status)  # noqa: E731
    base = dict(shown={"gene": "ASXL1", "coding_change": "NM_1:c.1A>C", "consequence": "splice_region_variant,stop_gained"}, call={"selected_alt_dosage": 1}, scores={"revel": 0.7, "cadd_phred": 20},
                clinvar=None, relations={"MOTHER": "0/0", "FATHER": "0/0"}, trio_status=None, evidence=[], criteria=[{"criterion": "PM2", "strength": None}], result=None, findings=[])
    facts = draft_facts(population=[seen("GLOBAL", None, "NOT_FOUND")], **base)
    assert (facts["effect"], facts["copies"], facts["frequency"], facts["absent_where_read"], facts["population_status"]) == ("stop_gained", 1, None, False, "NOT_FOUND")
    assert facts["origin"] == "DE_NOVO_CANDIDATE" and facts["parents_confirmed"] is False and facts["scores"] == {"REVEL": 0.7} and facts["criteria"] == []
    assert draft_facts(population=[seen("GLOBAL", 0.0)], **base)["absent_where_read"] is True
    assert draft_facts(population=[], **{**base, "relations": {}})["origin"] is None
    assert draft_facts(population=[seen("GLOBAL", 0.2, "SOURCE_QC_FAILED")], **base)["population_status"] == "SOURCE_QC_FAILED"
    no_call = draft_facts(population=[], **{**base, "call": {"selected_alt_dosage": 0, "zygosity": "NO_CALL"}})
    assert (no_call["copies"], no_call["unclear"]) == (None, True)          # "was found" would be wrong
    man = draft_facts(population=[], **{**base, "call": {"selected_alt_dosage": 2, "zygosity": "HEMIZYGOUS_ALTERNATE"}})
    assert (man["copies"], man["unclear"]) == (None, False)


def test_only_a_variant_that_can_explain_the_patient_explains_the_patient(monkeypatch):
    """A carrier of one recessive copy, or a secondary finding, must not speak against the variant of another gene (N326)."""
    from backend.app.infrastructure.db.models import Evidence, ReportabilityDecision, SecondaryFindingDecision
    from backend.app.review.suggestions import _explaining

    engine, analysis = create_engine("sqlite://"), uuid4()
    for model in (Evidence, ReportabilityDecision, SecondaryFindingDecision):
        model.__table__.create(engine)
    carrier, dominant, two_copies, secondary, unknown = (uuid4() for _ in range(5))
    dosage = {two_copies: 2}
    monkeypatch.setattr("backend.app.domain.sample_call.get_analysis_sample_calls", lambda _db, _a, ids: {v: {"selected_alt_dosage": dosage.get(v, 1)} for v in ids})
    with Session(engine) as db:
        for n, (v, moi) in enumerate(((carrier, "AR"), (dominant, "AD"), (two_copies, "AR"), (secondary, "AD"))):
            db.add(Evidence(id=uuid4(), variant_id=v, analysis_id=analysis, evidence_type="GENE_DISEASE", statement="s", direction="NEUTRAL", source_name="ClinGen", payload={"moi": moi},
                            created_by_type="SYSTEM", created_by_id="x", evidence_fingerprint=str(n)))
        db.add(SecondaryFindingDecision(id=uuid4(), analysis_id=analysis, variant_id=secondary, version=1, policy_name="p", policy_version="1", eligibility="ELIGIBLE",
                                        consent_status="ACCEPTED", disposition="REPORT", status="FINAL"))
        db.commit()
        shown = {v: {"gene": str(v)} for v in (carrier, dominant, two_copies, secondary, unknown)}
        assert set(_explaining(db, analysis, dict.fromkeys(shown, "PATHOGENIC"), shown)) == {dominant, two_copies}
        shown[carrier]["gene"] = shown[unknown]["gene"] = "SAME"                       # two disease-causing variants in one gene
        assert set(_explaining(db, analysis, dict.fromkeys(shown, "PATHOGENIC"), shown)) == {carrier, unknown, dominant, two_copies}
