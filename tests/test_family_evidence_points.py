"""Worked examples taken from the ClinGen SVI recommendations themselves."""
import pytest

from backend.app.acmg.family_evidence import (
    DeNovoObservation as D,
    FamilyEvidenceError,
    InTransObservation as T,
    score_de_novo,
    score_pm3,
)


def test_svi_nipbl_example_reaches_very_strong():
    result = score_de_novo([
        D("p1", "HIGHLY_SPECIFIC", True), D("p2", "HIGHLY_SPECIFIC", False), D("p3", "HIGHLY_SPECIFIC", False),
    ], criterion="PS2")
    assert (result.points, result.strength) == (4.0, "VERY_STRONG")


def test_svi_sik1_examples_moderate_then_strong():
    assert score_de_novo([D("p1", "CONSISTENT_NOT_SPECIFIC", True)], criterion="PS2").strength == "MODERATE"
    three = score_de_novo([D(f"p{i}", "CONSISTENT_NOT_SPECIFIC", True) for i in range(3)], criterion="PS2")
    assert (three.points, three.strength) == (3.0, "STRONG")


def test_svi_ash1l_examples_supporting_then_moderate():
    one = score_de_novo([D("p1", "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY", True)], criterion="PS2")
    assert (one.points, one.strength) == (0.5, "SUPPORTING")
    two = score_de_novo([D(f"p{i}", "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY", True) for i in range(2)], criterion="PS2")
    assert (two.points, two.strength) == (1.0, "MODERATE")


def test_high_heterogeneity_contribution_is_capped_at_one_point():
    result = score_de_novo([D(f"p{i}", "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY", True) for i in range(5)], criterion="PM6")
    assert result.points == 1.0
    assert any("capped" in n for n in result.notes)


def test_inconsistent_phenotype_and_untested_parents_award_nothing():
    assert score_de_novo([D("p1", "NOT_CONSISTENT", False)], criterion="PS2").strength is None
    assert score_de_novo([D("p1", "HIGHLY_SPECIFIC", True, parents_tested=False)], criterion="PS2").points == 0.0


def test_recessive_gene_without_second_variant_drops_one_level():
    result = score_de_novo([D("p1", "HIGHLY_SPECIFIC", True)], criterion="PS2",
                           autosomal_recessive_without_second_variant=True)
    assert result.strength == "MODERATE"


def test_same_proband_cannot_be_counted_twice():
    with pytest.raises(FamilyEvidenceError):
        score_de_novo([D("p1", "HIGHLY_SPECIFIC", True), D("p1", "HIGHLY_SPECIFIC", True)], criterion="PS2")


def test_svi_pah_example_reaches_pm3_strong():
    result = score_pm3([T("p1", "LIKELY_PATHOGENIC", True), T("p2", "PATHOGENIC", True)])
    assert (result.points, result.strength) == (2.0, "STRONG")


def test_phase_unknown_weights_and_caps():
    assert score_pm3([T("p1", "PATHOGENIC", False)]).points == 0.5
    assert score_pm3([T("p1", "LIKELY_PATHOGENIC", False)]).points == 0.25
    homozygous = score_pm3([T(f"h{i}", "HOMOZYGOUS", False) for i in range(4)])
    assert homozygous.points == 1.0 and homozygous.strength == "MODERATE"
    vus = score_pm3([T(f"v{i}", "VUS", True) for i in range(4)])
    assert vus.points == 0.5 and vus.strength == "SUPPORTING"
    assert score_pm3([T("v1", "VUS", False)]).points == 0.0


def test_pm3_requires_affected_proband_and_rare_variants():
    assert score_pm3([T("p1", "PATHOGENIC", True, proband_affected=False)]).points == 0.0
    assert score_pm3([T("p1", "PATHOGENIC", True, variants_meet_pm2=False)]).points == 0.0


def test_calculator_endpoints_return_suggestion_requiring_reviewer():
    from types import SimpleNamespace
    from uuid import uuid4

    from backend.app.api.v1 import acmg

    principal = SimpleNamespace(user_id=uuid4(), organization_id=uuid4(), role="clinical_geneticist")
    result = acmg.de_novo_points(acmg.DeNovoPointsRequest(criterion="PS2", observations=[
        {"proband_id": "p1", "phenotypic_consistency": "HIGHLY_SPECIFIC", "parental_relationships_confirmed": True},
    ]), principal)
    assert result["suggested_strength"] == "STRONG" and result["requires_reviewer_confirmation"] is True
    pm3 = acmg.in_trans_points(acmg.InTransPointsRequest(observations=[
        {"proband_id": "p1", "other_allele": "PATHOGENIC", "phase_confirmed": True},
    ]), principal)
    assert pm3["suggested_strength"] == "MODERATE"
