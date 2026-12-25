"""PP1/BS4 calculator (Jarvik & Browning 2016)."""
import pytest

from backend.app.acmg.family_evidence import FamilyEvidenceError, SegregationObservation as S, score_segregation


def _family(affected_carriers, extra=()):
    return [S("proband", True, True, is_proband=True), *[S(f"r{i}", True, True) for i in range(affected_carriers)], *extra]


@pytest.mark.parametrize("n,strength", [(2, None), (3, "SUPPORTING"), (4, "SUPPORTING"), (5, "MODERATE"), (7, "STRONG")])
def test_meioses_to_strength(n, strength):
    out = score_segregation(_family(n))
    assert out["criterion"] == "PP1" and out["meioses"] == n and out["suggested_strength"] == strength


def test_lod_is_reported():
    assert score_segregation(_family(3))["lod"] == 0.9


def test_affected_non_carrier_suggests_bs4_with_caution():
    out = score_segregation(_family(2, [S("aunt", True, False)]))
    assert out["criterion"] == "BS4" and out["non_segregating"] == ["aunt"] and "phenocopies" in out["recommendation"]


def test_unaffected_carriers_are_flagged_not_counted():
    out = score_segregation(_family(3, [S("uncle", False, True)]))
    assert out["meioses"] == 3 and any("penetrance" in n for n in out["notes"])


def test_recessive_needs_manual_counting():
    with pytest.raises(FamilyEvidenceError):
        score_segregation(_family(3), inheritance="AUTOSOMAL_RECESSIVE")
