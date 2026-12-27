"""One observation counted twice, or two criteria against each other (N286)."""
from backend.app.review.service import combination_notes


def test_double_and_opposite_criteria_are_named():
    assert "PM6" in combination_notes({"PS2", "PM6"})[0] and "PVS1 alone" in combination_notes({"PVS1", "PP3", "PM2"})[0]
    assert "contradict" in combination_notes({"PP3", "BP4"})[0]
    assert len(combination_notes({"PS2", "PM6", "PP1", "BS4"})) == 2


def test_usual_combinations_are_silent():
    assert combination_notes({"PVS1", "PM2", "PS2", "PP1", "PP4"}) == [] == combination_notes({"BA1", "BP4"}) == combination_notes(set())
