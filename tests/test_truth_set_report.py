from scripts.validation.truth_set_report import compare, dosage

A, B, C = ("chr1", 10, "A", "G"), ("chr1", 20, "AT", "A"), ("chr1", 30, "C", "T")


def test_a_variant_the_caller_missed_is_not_blamed_on_siraloom():
    report = compare({A: 1, B: 2, C: 1}, {A: 1, B: 2}, {A: 1, B: 2}, {A, B})
    assert report["passed"] and report["by_type"]["SNV"]["siraloom_sensitivity"] == 0.5
    assert report["genotype_equals_truth"] == 2


def test_lost_added_changed_and_unannotated_each_fail():
    truth = {A: 1, B: 2}
    assert not compare(truth, {A: 1, B: 2}, {A: 1})["passed"]
    assert not compare(truth, {A: 1}, {A: 1, C: 1})["passed"]
    assert compare(truth, {A: 1}, {A: 2})["genotype_changed_by_siraloom"] == 1
    assert compare(truth, {A: 1}, {A: 1}, set())["without_stored_annotation"] == 1


def test_dosage():
    assert [dosage(g) for g in ("0/1", "1|1", "./1", "1", "./.", "0/0")] == [1, 2, 1, 1, 0, 0]
