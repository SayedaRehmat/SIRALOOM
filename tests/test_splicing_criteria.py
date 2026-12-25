"""PP3/BP4 with SpliceAI per ClinGen SVI splicing recommendations (Walker et al. 2023)."""
import pytest

from backend.app.acmg.assessment_service import _with_splicing_prediction
from backend.app.acmg.evaluators import EvaluatorResult, evaluate_splicing_pp3_bp4


def _ctx(consequence):
    return {"consequence": consequence}


def test_thresholds():
    assert evaluate_splicing_pp3_bp4(_ctx("intron_variant"), {"spliceai": 0.45}, criterion="PP3").status == "PROPOSED"
    assert evaluate_splicing_pp3_bp4(_ctx("intron_variant"), {"spliceai": 0.15}, criterion="PP3").status == "NOT_MET"
    assert evaluate_splicing_pp3_bp4(_ctx("synonymous_variant"), {"spliceai": 0.05}, criterion="BP4").status == "PROPOSED"
    assert evaluate_splicing_pp3_bp4(_ctx("synonymous_variant"), {"spliceai": 0.15}, criterion="BP4").status == "NOT_MET"
    assert evaluate_splicing_pp3_bp4(_ctx("intron_variant"), {}, criterion="PP3") is None  # no licensed SpliceAI


def _missense(criterion, status):
    return EvaluatorResult(criterion, status == "PROPOSED", "SUPPORTING" if status == "PROPOSED" else None,
                           "PATHOGENIC" if criterion == "PP3" else "BENIGN", status, "REVEL", evidence_ids=("e",))


def test_pp3_from_splicing_when_missense_predictor_does_not_apply():
    out = _with_splicing_prediction(_missense("PP3", "NOT_MET"), _ctx("synonymous_variant"), {"spliceai": 0.6})
    assert out.status == "PROPOSED" and out.metadata["predictor"] == "SpliceAI"


def test_pp3_counted_once_when_both_predict_damage():
    original = _missense("PP3", "PROPOSED")
    assert _with_splicing_prediction(original, _ctx("missense_variant"), {"spliceai": 0.9}) is original


def test_missense_bp4_needs_splicing_benign_too():
    out = _with_splicing_prediction(_missense("BP4", "PROPOSED"), _ctx("missense_variant"), {"spliceai": 0.3})
    assert out.status == "NOT_MET" and "splicing impact" in out.reason
    kept = _with_splicing_prediction(_missense("BP4", "PROPOSED"), _ctx("missense_variant"), {"spliceai": 0.02})
    assert kept.status == "PROPOSED"


def test_non_missense_bp4_from_splicing_alone():
    out = _with_splicing_prediction(_missense("BP4", "NOT_MET"), _ctx("intron_variant"), {"spliceai": 0.01})
    assert out.status == "PROPOSED" and out.metadata["splice_evidence"] is True


def test_without_spliceai_nothing_changes():
    original = _missense("BP4", "PROPOSED")
    assert _with_splicing_prediction(original, _ctx("missense_variant"), {}) is original


@pytest.mark.parametrize("consequence", ["stop_gained", "frameshift_variant", "splice_donor_variant,intron_variant", "start_lost", "stop_lost", "inframe_deletion"])
def test_a_quiet_splicing_score_is_no_benign_evidence_for_a_protein_change(consequence):
    # Seen when SpliceAI was installed for practice: a new nonsense variant with score 0.00 was given BP4.
    assert evaluate_splicing_pp3_bp4(_ctx(consequence), {"spliceai": 0.0}, criterion="BP4").status == "NOT_MET"


def test_pp3_is_not_added_to_pvs1():
    result = evaluate_splicing_pp3_bp4(_ctx("splice_donor_variant"), {"spliceai": 0.97}, criterion="PP3")
    assert result.status == "REQUIRES_REVIEW" and "PVS1" in result.reason
    base = EvaluatorResult("PP3", False, None, "PATHOGENIC", "REQUIRES_REVIEW", "REVEL has no score.")
    assert _with_splicing_prediction(base, _ctx("splice_donor_variant"), {"spliceai": 0.97}).status == "REQUIRES_REVIEW"


def test_a_splicing_score_that_settles_nothing_is_still_shown():
    base = EvaluatorResult("PP3", False, None, "PATHOGENIC", "REQUIRES_REVIEW", "REVEL has no score.")
    assert "0.15" in _with_splicing_prediction(base, _ctx("intron_variant"), {"spliceai": 0.15}).reason
