"""The ACMG/ClinGen points of 2020 (Riggs et al., Tables 1 and 2)."""
import pytest

from backend.app.cnv.points import CRITERIA, GAIN, LOSS, PointsError, classification, gene_number_criterion, hundredths, score


def test_the_limits_of_the_classes_are_exact():
    assert [classification(v) for v in (100, 99, 98, 90, 89, 0, -89, -90, -98, -99, -100)] == [
        "PATHOGENIC", "PATHOGENIC", "LIKELY_PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "VUS", "VUS", "LIKELY_BENIGN", "LIKELY_BENIGN", "BENIGN", "BENIGN"]
    # With floating-point numbers 0.90 + 0.09 is not certain to be 0.99.
    assert hundredths(0.9) + hundredths("0.09") == 99
    with pytest.raises(PointsError):
        hundredths(0.333)


def test_the_number_of_genes_counts_differently_for_losses_and_gains():
    assert [gene_number_criterion(LOSS, n) for n in (0, 24, 25, 34, 35)] == ["3A", "3A", "3B", "3B", "3C"]
    assert [gene_number_criterion(GAIN, n) for n in (34, 35, 49, 50)] == ["3A", "3B", "3B", "3C"]


def test_examples_worked_by_hand():
    whole_gene = score(LOSS, [("1A", 0), ("2A", 100), ("3A", 0)])
    assert (whole_gene.text, whole_gene.result) == ("1.00", "PATHOGENIC")
    # Loss of the 5' end (0.90) with one confirmed de novo case of the patient (0.45).
    assert score(LOSS, [("1A", 0), ("2C-1", 90), ("3A", 0), ("5A", 45)]).result == "PATHOGENIC"
    assert score(LOSS, [("1A", 0), ("2C-1", 90), ("3A", 0)]).result == "LIKELY_PATHOGENIC"
    assert score(LOSS, [("1B", -60), ("3A", 0)]).result == "VUS"
    assert score(GAIN, [("1A", 0), ("3A", 0), ("4O", -100)]).result == "BENIGN"
    assert score(GAIN, [("1A", 0), ("3A", 0), ("5H", 15)]).total == 15


def test_two_haploinsufficient_genes_are_not_twice_as_pathogenic():
    both = score(LOSS, [("1A", 0), ("2A", 100), ("2E", 90), ("3A", 0), ("4O", -100)])
    assert both.counted["2E"] == 0 and both.total == 0


def test_cases_of_one_kind_have_a_common_maximum():
    assert score(LOSS, [("4A", 90), ("4B", 60), ("4C", 30)]).total == 90


@pytest.mark.parametrize("kind,entries,reason", [
    (LOSS, [("2K", 45)], "not a criterion"), (LOSS, [("2A", 90)], "allows"), (LOSS, [("4O", 10)], "allows"), (LOSS, [("5H", 45)], "allows"),
    (LOSS, [("3A", 0), ("3B", 45)], "Only one"), (LOSS, [("5F", 0), ("5B", -30)], "Only one"), (LOSS, [("1A", 0), ("1A", 0)], "twice")])
def test_entries_outside_the_published_tables_are_refused(kind, entries, reason):
    with pytest.raises(PointsError, match=reason):
        score(kind, entries)


def test_both_tables_are_complete():
    assert len(CRITERIA[LOSS]) == 2 + 12 + 3 + 15 + 8 and len(CRITERIA[GAIN]) == 2 + 12 + 3 + 15 + 8
    assert CRITERIA[LOSS]["5H"].points == 30 and CRITERIA[GAIN]["5H"].points == 15     # the two tables differ here
