"""One observation counted twice, or two criteria against each other (N286)."""
from backend.app.review.service import combination_notes


def test_double_and_opposite_criteria_are_named():
    assert "PM6" in combination_notes({"PS2", "PM6"})[0] and "PVS1 alone" in combination_notes({"PVS1", "PP3", "PM2"})[0]
    assert "contradict" in combination_notes({"PP3", "BP4"})[0]
    assert len(combination_notes({"PS2", "PM6", "PP1", "BS4"})) == 2


def test_usual_combinations_are_silent():
    assert combination_notes({"PVS1", "PM2", "PS2", "PP1", "PP4"}) == [] == combination_notes({"BA1", "BP4"}) == combination_notes(set())


def test_published_limits_for_two_criteria_together():
    """PP3 and PM1: at most strong (Pejaver et al. 2022). PP1 and PP4: at most five points (Biesecker et al. 2024)."""
    assert "at most strong" in combination_notes({"PP3", "PM1"}, {"PP3": 4, "PM1": 2})[0]
    assert combination_notes({"PP3", "PM1"}, {"PP3": 2, "PM1": 2}) == []
    assert "at most 5" in combination_notes({"PP1", "PP4"}, {"PP1": 4, "PP4": 2})[0]
    assert combination_notes({"PP1", "PP4"}, {"PP1": 4, "PP4": 1}) == []
