"""How an expert panel combines criteria: read from the registry's own table and comments (N431)."""
from types import SimpleNamespace

import pytest

from backend.app.acmg.combination_method import MODIFIED_ACMG, POINT_BASED, STANDARD_ACMG, added_rules, detect_combination_method
from backend.app.acmg.engine import ACMGEngine, CriterionAssessment
from backend.app.acmg.expert_panels import DELIVERED, read, snapshots

ONE_STRONG = ["LIKELY_BENIGN", [["BENIGN", "STRONG", 1]]]


@pytest.fixture(scope="module")
def methods():
    return {s.specification_id: detect_combination_method(SimpleNamespace(criteria=s.criteria, raw_payload=s.raw_entity)) for s in snapshots(read(DELIVERED))}


def _class(rules, *criteria):
    return ACMGEngine(rules=rules).classify([CriterionAssessment(c, s, "BENIGN" if c[0] == "B" else "PATHOGENIC") for c, s in criteria]).classification


def test_panels_that_tell_to_disregard_the_table_are_not_combined_by_it(methods):
    """SCN1A, SCN2A, SCN3A, SCN8A, SCN1B and RS1 use points; BRCA1 and BRCA2 a document. All got the table of 2015."""
    assert {methods[i].method for i in ("GN067", "GN068", "GN069", "GN070", "GN076", "GN126")} == {POINT_BASED}
    assert {methods[i].method for i in ("GN092", "GN097")} == {MODIFIED_ACMG}


def test_one_strong_benign_criterion_is_enough_where_the_panel_says_so(methods):
    ptpn11, pah = methods["GN043"], methods["GN006"]
    assert ptpn11.method == pah.method == STANDARD_ACMG
    assert ptpn11.metadata["combining_rules"] == [ONE_STRONG] and "combining_rules" not in pah.metadata
    assert _class([ONE_STRONG], ("BS1", "STRONG")) == "LIKELY_BENIGN" and _class(None, ("BS1", "STRONG")) == "VUS"


def test_the_panels_table_only_adds():
    assert _class([ONE_STRONG], ("PVS1", "VERY_STRONG"), ("PM2", "SUPPORTING")) == "LIKELY_PATHOGENIC"
    assert _class([ONE_STRONG], ("BS1", "STRONG"), ("BS2", "STRONG")) == "BENIGN"
    assert _class([ONE_STRONG], ("BP4", "SUPPORTING")) == "VUS"
    assert _class([ONE_STRONG], ("BS1", "STRONG"), ("PM2", "SUPPORTING")) == "VUS"      # a contradiction stays with the reviewer
    assert added_rules({}) == []


def test_the_reviewers_class_follows_the_same_rules():
    from backend.app.review.awaiting import suggested_class

    row = {"criterion": "BS1", "strength": "STRONG", "direction": "BENIGN", "combination_method": STANDARD_ACMG}
    assert suggested_class([row]) == "VUS" and suggested_class([{**row, "combining_rules": [ONE_STRONG]}]) == "LIKELY_BENIGN"
