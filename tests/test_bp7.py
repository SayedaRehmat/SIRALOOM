"""BP7 per ClinGen SVI splicing (Walker et al. 2023)."""
import pytest

from backend.app.acmg.evaluators import _intronic_offset, evaluate_bp7
from backend.app.acmg.general_specification import general_specification_criteria


@pytest.mark.parametrize("c,offset", [("ENST1.1:c.123+8A>G", 8), ("c.124-25C>T", -25), ("c.-15+3G>A", 3), ("c.123A>G", None)])
def test_intronic_offset(c, offset):
    assert _intronic_offset(c) == offset


def _ctx(consequence, c=None):
    return {"consequence": consequence, "hgvs_c": c}


def test_synonymous_with_low_spliceai_is_proposed():
    out = evaluate_bp7(_ctx("synonymous_variant", "c.30C>T"), {"spliceai": 0.02})
    assert out.status == "PROPOSED" and out.strength == "SUPPORTING"


def test_deep_intronic_boundaries():
    assert evaluate_bp7(_ctx("intron_variant", "c.123+7A>G"), {"spliceai": 0.0}).status == "PROPOSED"
    assert evaluate_bp7(_ctx("intron_variant", "c.124-21A>G"), {"spliceai": 0.0}).status == "PROPOSED"
    assert evaluate_bp7(_ctx("intron_variant", "c.124-20A>G"), {"spliceai": 0.0}).status == "NOT_MET"


def test_splice_region_and_high_score_and_missing_score():
    assert evaluate_bp7(_ctx("splice_region_variant,synonymous_variant"), {"spliceai": 0.0}).status == "NOT_MET"
    assert evaluate_bp7(_ctx("synonymous_variant"), {"spliceai": 0.3}).status == "NOT_MET"
    assert evaluate_bp7(_ctx("synonymous_variant"), {}).status == "REQUIRES_REVIEW"
    assert evaluate_bp7(_ctx("missense_variant"), {"spliceai": 0.0}).status == "NOT_MET"


def test_general_specification_automates_bp7():
    criteria = general_specification_criteria()
    assert criteria["BP7"]["sources"] == ["WALKER_2023"] and "assessment" not in criteria["BP7"]
