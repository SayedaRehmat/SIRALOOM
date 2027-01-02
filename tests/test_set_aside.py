"""Seen on screen: the report asked for a class on all 21 candidates; a real exome has hundreds, and a case without a
finding could not be reported at all."""
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.app.api.v1.review import SetAsideRequest, bring_candidate_back, review_awaiting, set_candidates_aside
from backend.app.infrastructure.db.candidate_set_asides import CandidateSetAside
from backend.app.infrastructure.db.models import ACMGAssessment, AuditEvent, Classification, Variant
from backend.app.reporting.reportability import final_reportability_state
from backend.app.reporting.service import _set_aside_disclosure
from backend.app.review.gate import classification_gate_complete
from tests.test_review_queue import seed


@pytest.fixture
def case(monkeypatch):
    from backend.app.domain import candidate_scope
    from backend.app.domain.candidate_scope import CandidateScope

    db, principal, analysis, classified = seed()
    db.query(Classification).delete()
    ids = [classified.id]
    for position, criteria in ((1, ()), (2, (("PVS1", "VERY_STRONG"), ("PM2", "SUPPORTING")))):
        row = Variant(id=uuid4(), genome_build="GRCh38", chromosome="20", position=position, reference="C", alternate="T",
                      normalization_status="NORMALIZED", canonical_key=f"k{position}", identifiers={})
        db.add(row)
        db.flush()
        for criterion, strength in criteria:
            db.add(ACMGAssessment(id=uuid4(), variant_id=row.id, analysis_id=analysis.id, framework_name="ACMG/AMP", framework_version="2015",
                                  criterion=criterion, state="PROPOSED",
                                  automated_assessment={"strength": strength, "direction": "PATHOGENIC", "combination_method": "STANDARD_ACMG_AMP"}))
        ids.append(row.id)
    db.commit()
    scope = CandidateScope("CLINICAL_CANDIDATES", 0.02, frozenset(ids), len(ids), len(ids), 0, 0)
    for target in (candidate_scope, __import__("backend.app.review.gate", fromlist=["x"])):
        monkeypatch.setattr(target, "compute_candidate_scope", lambda *_: scope)
    monkeypatch.setattr("backend.app.domain.variant_manifest.outside_manifest", lambda *_: set())
    monkeypatch.setattr("backend.app.review.gate.outside_manifest", lambda *_: set())
    return db, principal, analysis, ids


def close(case, **body):
    db, principal, analysis, _ = case
    return set_candidates_aside(analysis.id, SetAsideRequest(**body), db=db, principal=principal)


def test_closing_the_rest_leaves_the_disease_variant_for_its_own_decision(case):
    db, principal, analysis, (first, second, strong) = case
    result = close(case, reason_code="PHENOTYPE_DOES_NOT_FIT", reason="No match with the findings")
    assert result == {"set_aside": 2, "still_open": 1}
    assert not classification_gate_complete(db, analysis.id)
    listed = review_awaiting(analysis.id, db=db, principal=principal)
    assert {i["variant_id"] for i in listed["set_aside"]} == {str(first), str(second)}
    assert listed["set_aside_total"] == 2
    assert [(i["variant_id"], i["can_set_aside"]) for i in listed["items"]] == [(str(strong), False)]
    with pytest.raises(HTTPException) as refused:
        close(case, variant_ids=[strong], reason_code="OTHER", reason="not wanted")
    assert refused.value.status_code == 422
    event = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "CANDIDATES_SET_ASIDE"))
    assert event.after_state["count"] == 2 and event.reason == "No match with the findings"


def test_a_case_without_a_finding_can_be_reported_and_says_what_was_considered(case):
    db, _, analysis, ids = case
    db.query(ACMGAssessment).delete()
    db.commit()
    assert any("no decision" in e or "No variant classification" in e for e in final_reportability_state(db, analysis.id)[1])
    close(case, reason_code="NOT_ENOUGH_EVIDENCE", reason="Reviewed one by one")
    assert classification_gate_complete(db, analysis.id)
    assert final_reportability_state(db, analysis.id) == (True, [])
    assert "3 further rare variant(s)" in _set_aside_disclosure(db, analysis.id)


def test_a_closed_candidate_can_be_brought_back_and_closed_again(case):
    db, principal, analysis, (first, *_) = case
    close(case, variant_ids=[first], reason_code="TECHNICAL_ARTEFACT")
    bring_candidate_back(analysis.id, first, db=db, principal=principal)
    close(case, variant_ids=[first], reason_code="INHERITANCE_DOES_NOT_FIT")
    rows = db.scalars(select(CandidateSetAside).where(CandidateSetAside.variant_id == first)).all()
    assert sorted(r.withdrawn_at is None for r in rows) == [False, True]


def test_all_at_once_needs_a_written_reason(case):
    with pytest.raises(HTTPException):
        close(case, reason_code="PHENOTYPE_DOES_NOT_FIT")


def test_a_reanalysis_closes_again_only_what_was_closed_before_with_the_same_evidence(case, monkeypatch):
    """Customer walk: every reanalysis asked for the same 17 decisions again."""
    from datetime import timedelta

    from backend.app.infrastructure.db.models import Analysis

    db, principal, analysis, (first, second, strong) = case
    close(case, variant_ids=[first], reason_code="PHENOTYPE_DOES_NOT_FIT", reason="No match")
    close(case, variant_ids=[second], reason_code="TECHNICAL_ARTEFACT")
    newer = Analysis(id=uuid4(), case_id=analysis.case_id, analysis_type=analysis.analysis_type, workflow_id=analysis.workflow_id,
                     workflow_version=analysis.workflow_version, status="REQUIRES_REVIEW", reference_build="GRCh38", configuration={},
                     created_at=analysis.created_at + timedelta(days=30))
    db.add(newer)
    db.add(ACMGAssessment(id=uuid4(), variant_id=second, analysis_id=newer.id, framework_name="ACMG/AMP", framework_version="2015",
                          criterion="PM2", state="PROPOSED", automated_assessment={"strength": "SUPPORTING", "direction": "PATHOGENIC"}))
    db.commit()
    listed = review_awaiting(newer.id, db=db, principal=principal)
    before = {i["variant_id"]: i["set_aside_before"] for i in listed["items"]}
    assert listed["as_before_total"] == 1 and before.get(str(second), {})["evidence_unchanged"] is False
    result = set_candidates_aside(newer.id, SetAsideRequest(as_before=True), db=db, principal=principal)
    assert result["set_aside"] == 1
    row = db.scalar(select(CandidateSetAside).where(CandidateSetAside.analysis_id == newer.id))
    assert (row.variant_id, row.reason_code, row.reason) == (first, "PHENOTYPE_DOES_NOT_FIT", "No match")


def test_a_rare_truncating_change_is_not_closed_together_with_the_rest(case):
    """First customer walk: "Close all others" also closed a splice-site and a frameshift variant nobody had opened."""
    from backend.app.infrastructure.db.models import Annotation

    db, principal, analysis, (first, second, strong) = case
    for vid, effect in ((first, "missense_variant"), (second, "splice_donor_variant")):
        db.add(Annotation(id=uuid4(), variant_id=vid, analysis_id=analysis.id, provider_name="VEP", provider_version="116", payload={"normalized": {"gene": "G", "effect": effect, "consequence": effect}}))
    db.commit()
    listed = review_awaiting(analysis.id, db=db, principal=principal)
    assert (listed["can_set_aside_total"], listed["choose_yourself_total"]) == (2, 1)
    assert close(case, reason_code="PHENOTYPE_DOES_NOT_FIT", reason="No match with the findings")["set_aside"] == 1
    with pytest.raises(HTTPException):
        close(case, reason_code="PHENOTYPE_DOES_NOT_FIT", reason="No match with the findings")
    assert close(case, variant_ids=[second], reason_code="NOT_ENOUGH_EVIDENCE", reason="Looked at: gene without a disease")["set_aside"] == 1


def test_only_genes_without_any_disease_are_offered_for_ticking(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from backend.app.review import set_aside as module

    listed = tmp_path / "genes_to_disease.txt"
    listed.write_text("ncbi_gene_id\tgene_symbol\tassociation_type\tdisease_id\tsource\nNCBIGene:2160\tF11\tMENDELIAN\tOMIM:612416\tx\n")
    resource = SimpleNamespace(metadata_json={"execution": {"toolchain": {"gene_list": str(listed)}}})
    disease, other, unnamed = uuid4(), uuid4(), uuid4()
    fields = {disease: {"gene": "f11"}, other: {"gene": "OR52I2"}, unnamed: {"gene": None}}
    ask = lambda found: module.without_known_disease(SimpleNamespace(scalar=lambda _q: found), uuid4(), set(fields), fields)  # noqa: E731
    assert ask(resource) == [other]          # a variant without a gene name stays for a look of its own
    assert ask(None) == []                   # without the list nothing is claimed about a gene


def test_a_variant_that_clinvar_calls_pathogenic_is_closed_alone_and_with_words(case, monkeypatch):
    from backend.app.reporting.arabic import arabic_page

    db, principal, analysis, (first, second, strong) = case
    monkeypatch.setattr("backend.app.reporting.variant_report.clinvar_by_variant",
                        lambda _db, _analysis, ids: {v: ("Pathogenic", "") for v in ids if v == first})
    listed = review_awaiting(analysis.id, db=db, principal=principal)
    assert [i["variant_id"] for i in listed["items"] if i["closes_alone"]] == [str(first)]
    for refused in ({"variant_ids": [first]}, {"variant_ids": [first], "reason": "carrier"}, {"variant_ids": [first, second], "reason": "One copy, a carrier"}):
        with pytest.raises(HTTPException):
            close(case, reason_code="INHERITANCE_DOES_NOT_FIT", **refused)
    close(case, reason_code="PHENOTYPE_DOES_NOT_FIT", reason="No match with the findings")   # "all others" never takes it along
    assert first not in db.scalars(select(CandidateSetAside.variant_id)).all()
    assert close(case, variant_ids=[first], reason_code="INHERITANCE_DOES_NOT_FIT", reason="One copy, a carrier")["still_open"] == 1
    with pytest.raises(HTTPException):   # disease causing by the criteria of this laboratory: that one needs its class
        close(case, variant_ids=[strong], reason_code="OTHER", reason="Not wanted in the report")
    text = _set_aside_disclosure(db, analysis.id)
    assert "ClinVar lists 1 of them as pathogenic" in text
    assert "ClinVar lists" not in arabic_page(f"<html><head></head><body><p>{text}</p></body></html>")


def test_the_variant_table_says_that_a_person_closed_it(case):
    from backend.app.reporting.variant_report import build_variant_rows

    db, _, analysis, (first, second, strong) = case
    close(case, reason_code="PHENOTYPE_DOES_NOT_FIT", reason="No match with the findings")
    shown = {r["variant_id"]: r["review_status"] for r in build_variant_rows(db, analysis.id, {first, second, strong}, ids_from_manifest=True)}
    assert {str(k): v for k, v in shown.items()} == {
        str(first): "CLOSED_NOT_REPORTED", str(second): "CLOSED_NOT_REPORTED", str(strong): "NOT_REVIEWED"}
