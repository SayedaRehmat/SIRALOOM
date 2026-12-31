from backend.app.review.awaiting import net_points
from tests.test_set_aside import case  # noqa: F401


def _c(criterion, strength, direction):
    return {"criterion": criterion, "strength": strength, "direction": direction}


def test_a_rare_variant_with_a_benign_prediction_stands_below_a_plain_uncertain_one():
    benign_prediction = [_c("PM2", "SUPPORTING", "PATHOGENIC"), _c("BP4", "MODERATE", "BENIGN")]   # was first, as "conflicting"
    uncertain = [_c("PM2", "SUPPORTING", "PATHOGENIC"), _c("PP3", "MODERATE", "PATHOGENIC")]
    truncating_but_common = [_c("PVS1", "VERY_STRONG", "PATHOGENIC"), _c("BS1", "STRONG", "BENIGN")]
    assert net_points(truncating_but_common) > net_points(uncertain) > net_points([]) > net_points(benign_prediction)
    assert net_points([_c("PVS1", "VERY_STRONG", "PATHOGENIC"), _c("BA1", "STANDALONE", "BENIGN")]) < net_points(benign_prediction)


def test_a_variant_that_clinvar_knows_stands_first_also_without_a_criterion(case, monkeypatch):  # noqa: F811
    from backend.app.review.awaiting import awaiting_decision

    db, _, analysis, (first, second, _strong) = case
    monkeypatch.setattr("backend.app.reporting.variant_report.clinvar_by_variant", lambda *_: {first: ("Pathogenic", "")})
    items = awaiting_decision(db, analysis.id)["items"]
    assert [i["variant_id"] for i in items if i["known_in_clinvar"]] == [str(first)]
    assert str(second) != items[0]["variant_id"] and items[-1]["variant_id"] == str(second)


def test_what_the_laboratory_signed_before_stands_first_and_is_not_closed_with_the_others(case, monkeypatch):  # noqa: F811
    """A reanalysis of a genome: the splice variant signed as pathogenic was not among the 50 variants of the list (N380)."""
    from backend.app.review import set_aside
    from backend.app.review.awaiting import awaiting_decision

    db, _, analysis, (_first, second, _strong) = case
    assert awaiting_decision(db, analysis.id)["items"][-1]["variant_id"] == str(second)
    monkeypatch.setattr(set_aside, "signed_before", lambda _db, _a, ids: {second: "PATHOGENIC"} if second in ids else {})
    found = awaiting_decision(db, analysis.id, limit=2)
    assert str(second) in [i["variant_id"] for i in found["items"]]
    assert set_aside.undecided(db, analysis)["needs_own_decision"][second] == "CRITERIA"
