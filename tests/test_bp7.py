"""BP7 per ClinGen SVI splicing (Walker et al. 2023)."""
import pytest

from backend.app.acmg.evaluators import _intronic_offsets, evaluate_bp7
from backend.app.acmg.general_specification import general_specification_criteria


@pytest.mark.parametrize("c,offsets", [("ENST1.1:c.123+8A>G", [8]), ("c.124-25C>T", [-25]), ("c.-15+3G>A", [3]), ("c.123A>G", []),
                                       ("c.124-25_124-9del", [-25, -9])])
def test_intronic_offsets(c, offsets):
    assert _intronic_offsets(c) == offsets


def _ctx(consequence, c=None):
    return {"consequence": consequence, "hgvs_c": c}


def test_synonymous_with_low_spliceai_is_proposed():
    out = evaluate_bp7(_ctx("synonymous_variant", "c.30C>T"), {"spliceai": 0.02})
    assert out.status == "PROPOSED" and out.strength == "SUPPORTING"


def test_deep_intronic_boundaries():
    assert evaluate_bp7(_ctx("intron_variant", "c.123+7A>G"), {"spliceai": 0.0}).status == "PROPOSED"
    assert evaluate_bp7(_ctx("intron_variant", "c.124-21A>G"), {"spliceai": 0.0}).status == "PROPOSED"
    assert evaluate_bp7(_ctx("intron_variant", "c.124-20A>G"), {"spliceai": 0.0}).status == "NOT_MET"


def test_plus_seven_counts_although_vep_calls_it_splice_region():
    """GALT c.328+7T>C: the published limit is +7, VEP's name goes up to +8 (N433)."""
    assert evaluate_bp7(_ctx("splice_region_variant,intron_variant", "c.328+7T>C"), {"spliceai": 0.0}).status == "PROPOSED"
    assert evaluate_bp7(_ctx("splice_region_variant,intron_variant", "c.328+6T>C"), {"spliceai": 0.0}).status == "NOT_MET"


def test_a_deletion_must_lie_outside_with_both_ends():
    assert evaluate_bp7(_ctx("intron_variant", "c.124-25_124-9del"), {"spliceai": 0.0}).status == "NOT_MET"
    assert evaluate_bp7(_ctx("intron_variant", "c.123+9_124-30del"), {"spliceai": 0.0}).status == "NOT_MET"
    assert evaluate_bp7(_ctx("intron_variant", "c.123+9_123+12del"), {"spliceai": 0.0}).status == "PROPOSED"


def test_splice_region_and_high_score_and_missing_score():
    assert evaluate_bp7(_ctx("splice_region_variant,synonymous_variant"), {"spliceai": 0.0}).status == "REQUIRES_REVIEW"
    assert evaluate_bp7(_ctx("synonymous_variant"), {"spliceai": 0.3}).status == "NOT_MET"
    assert evaluate_bp7(_ctx("synonymous_variant"), {}).status == "REQUIRES_REVIEW"
    assert evaluate_bp7(_ctx("missense_variant"), {"spliceai": 0.0}).status == "NOT_MET"


def test_general_specification_automates_bp7():
    criteria = general_specification_criteria()
    assert criteria["BP7"]["sources"] == ["WALKER_2023"] and "assessment" not in criteria["BP7"]
