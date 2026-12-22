import pytest

from backend.app.acmg.engine import CriterionAssessment
from backend.app.acmg.points import classify_points, summarize_points


def a(code, strength, direction, status="PROPOSED"):
    return CriterionAssessment(criterion=code, strength=strength, direction=direction, status=status)


@pytest.mark.parametrize(("total", "expected"), [
    (10, "PATHOGENIC"), (15, "PATHOGENIC"), (9, "LIKELY_PATHOGENIC"), (6, "LIKELY_PATHOGENIC"),
    (5, "VUS"), (0, "VUS"), (-1, "LIKELY_BENIGN"), (-6, "LIKELY_BENIGN"), (-7, "BENIGN"), (-12, "BENIGN"),
])
def test_published_tavtigian_thresholds(total, expected):
    assert classify_points(total) == expected


def test_point_sum_by_strength_and_direction():
    summary = summarize_points([
        a("PVS1", "VERY_STRONG", "PATHOGENIC"),   # 8
        a("PM2", "SUPPORTING", "PATHOGENIC"),     # 1  (PM2_Supporting per ClinGen SVI)
        a("PP3", "MODERATE", "PATHOGENIC"),       # 2  (calibrated PP3_Moderate)
        a("BP4", "SUPPORTING", "BENIGN", status="REJECTED"),  # not counted
    ])
    assert summary.total == 11 and summary.classification == "PATHOGENIC"
    assert [c["points"] for c in summary.contributions] == [8, 1, 2]


def test_conflicting_evidence_is_summed_not_hidden():
    summary = summarize_points([a("PS3", "STRONG", "PATHOGENIC"), a("BS1", "STRONG", "BENIGN"), a("PP1", "SUPPORTING", "PATHOGENIC")])
    assert (summary.pathogenic_points, summary.benign_points, summary.total) == (5, -4, 1)
    assert summary.classification == "VUS"


def test_ba1_is_standalone_and_excluded_from_sum():
    summary = summarize_points([a("BA1", "STANDALONE", "BENIGN"), a("PM2", "SUPPORTING", "PATHOGENIC")])
    assert summary.standalone_benign and summary.classification == "BENIGN" and summary.total == 1


def test_review_bundle_points_follow_reviewer_decisions():
    from types import SimpleNamespace
    from backend.app.review.service import _review_points

    rows = [
        SimpleNamespace(criterion="PVS1", state="ACCEPTED", final_assessment={"strength": "STRONG", "direction": "PATHOGENIC"}, automated_assessment={"strength": "VERY_STRONG", "direction": "PATHOGENIC", "applicable": True}),
        SimpleNamespace(criterion="PM2", state="PROPOSED", final_assessment=None, automated_assessment={"strength": "SUPPORTING", "direction": "PATHOGENIC", "applicable": True}),
        SimpleNamespace(criterion="BP4", state="REJECTED", final_assessment=None, automated_assessment={"strength": "SUPPORTING", "direction": "BENIGN", "applicable": True}),
        SimpleNamespace(criterion="PP3", state="PROPOSED", final_assessment=None, automated_assessment={"strength": None, "direction": "PATHOGENIC", "applicable": False}),
    ]
    points = _review_points(rows)
    assert points["total"] == 5  # PVS1 downgraded by reviewer to Strong (4) + PM2_Supporting (1)
    assert points["classification"] == "VUS"
    assert [c["criterion"] for c in points["contributions"]] == ["PVS1", "PM2"]


def test_a_criterion_accepted_on_the_page_still_counts():
    """Customer walk: accepting PVS1 and PM2 turned the shown total from 9 points to 0, because a decision stores no direction."""
    from types import SimpleNamespace
    from backend.app.review.service import _review_points

    def row(criterion, strength, automated_direction):
        return SimpleNamespace(criterion=criterion, state="ACCEPTED", final_assessment={"decision": "ACCEPT", "strength": strength},
                               automated_assessment={"strength": None, "direction": automated_direction})
    points = _review_points([row("PVS1", "VERY_STRONG", "UNKNOWN"), row("PM2", "SUPPORTING", "PATHOGENIC")])
    assert (points["total"], points["classification"]) == (9, "LIKELY_PATHOGENIC")
    assert _review_points([row("BS1", "STRONG", "UNKNOWN")])["total"] == -4
