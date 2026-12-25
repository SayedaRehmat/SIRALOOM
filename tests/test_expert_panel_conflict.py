"""Automated criteria never point against an expert-panel ClinVar classification of the same variant."""
import pytest

from backend.app.acmg.assessment_service import _expert_panel_conflict_guard
from backend.app.acmg.evaluators import EvaluatorResult

EXPERT_P = {"classification": "Pathogenic", "review_status": "reviewed by expert panel", "accession": "VCV000004027",
            "direction": "PATHOGENIC", "evidence_id": "e1"}


def _r(criterion, direction, status="PROPOSED"):
    return EvaluatorResult(criterion, True, "STRONG", direction, status, "allele frequency above threshold", ("x",))


def test_benign_proposal_against_expert_pathogenic_goes_to_review():
    out = _expert_panel_conflict_guard([_r("BS1", "BENIGN"), _r("PM2", "PATHOGENIC")], EXPERT_P)
    bs1, pm2 = out
    assert bs1.status == "REQUIRES_REVIEW" and not bs1.applicable and bs1.strength is None
    assert "VCV000004027" in bs1.reason and "reviewed by expert panel" in bs1.reason
    assert bs1.metadata["expert_panel_conflict"]["direction"] == "PATHOGENIC"
    assert pm2.status == "PROPOSED"


def test_pathogenic_proposal_against_expert_benign_goes_to_review():
    expert = {**EXPERT_P, "classification": "Benign", "direction": "BENIGN"}
    out = _expert_panel_conflict_guard([_r("PM2", "PATHOGENIC"), _r("BA1", "BENIGN")], expert)
    assert [r.status for r in out] == ["REQUIRES_REVIEW", "PROPOSED"]


def test_no_expert_or_uncertain_expert_changes_nothing():
    results = [_r("BS1", "BENIGN")]
    assert _expert_panel_conflict_guard(results, None) == results
    assert _expert_panel_conflict_guard(results, {**EXPERT_P, "classification": "Uncertain significance",
                                                  "direction": None}) == results


def test_already_reviewable_results_are_untouched():
    results = [_r("BS1", "BENIGN", status="NOT_MET")]
    assert _expert_panel_conflict_guard(results, EXPERT_P) == results


@pytest.mark.parametrize("classification", ["Pathogenic", "Pathogenic/Likely pathogenic", "Likely pathogenic"])      # the second: HBA2 c.*94A>G
def test_two_star_pathogenic_holds_back_benign_criteria(classification):
    """ClinVar Pathogenic with several agreeing submitters: automated benign evidence goes to review."""
    from types import SimpleNamespace

    import backend.app.acmg.assessment_service as svc

    rows = [SimpleNamespace(id="e1", payload={"review_status": "criteria provided, multiple submitters, no conflicts",
                                              "classification": classification, "accession": "VCV000000009"})]
    db = SimpleNamespace(scalars=lambda *_a, **_k: SimpleNamespace(all=lambda: rows))
    expert = svc._expert_assertion(db, "a", "v")
    assert expert and expert["direction"] == "PATHOGENIC"
    out = _expert_panel_conflict_guard([_r("BS1", "BENIGN"), _r("BP4", "BENIGN"), _r("PM2", "PATHOGENIC")], expert)
    assert [r.status for r in out] == ["REQUIRES_REVIEW", "REQUIRES_REVIEW", "PROPOSED"]


def test_single_submitter_does_not_trigger(monkeypatch):
    from types import SimpleNamespace

    import backend.app.acmg.assessment_service as svc

    rows = [SimpleNamespace(id="e1", payload={"review_status": "criteria provided, single submitter",
                                              "classification": "Pathogenic"})]
    db = SimpleNamespace(scalars=lambda *_a, **_k: SimpleNamespace(all=lambda: rows))
    assert svc._expert_assertion(db, "a", "v") is None
