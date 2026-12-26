from backend.app.review.awaiting import net_points


def _c(criterion, strength, direction):
    return {"criterion": criterion, "strength": strength, "direction": direction}


def test_a_rare_variant_with_a_benign_prediction_stands_below_a_plain_uncertain_one():
    benign_prediction = [_c("PM2", "SUPPORTING", "PATHOGENIC"), _c("BP4", "MODERATE", "BENIGN")]   # was first, as "conflicting"
    uncertain = [_c("PM2", "SUPPORTING", "PATHOGENIC"), _c("PP3", "MODERATE", "PATHOGENIC")]
    truncating_but_common = [_c("PVS1", "VERY_STRONG", "PATHOGENIC"), _c("BS1", "STRONG", "BENIGN")]
    assert net_points(truncating_but_common) > net_points(uncertain) > net_points([]) > net_points(benign_prediction)
    assert net_points([_c("PVS1", "VERY_STRONG", "PATHOGENIC"), _c("BA1", "STANDALONE", "BENIGN")]) < net_points(benign_prediction)
