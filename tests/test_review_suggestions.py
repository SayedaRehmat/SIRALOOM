"""What the family and the case say about criteria that a person decides (N312)."""
import pytest

from backend.app.review.suggestions import CaseFacts, Neighbour, Relative, suggest

READ = {"DP": 30, "GQ": 90, "AD": "30,0"}


def _facts(child="0/1", mother="0/0", father="0/0", *more, **facts):
    people = (Relative("Child", "PROBAND", "AFFECTED", child, facts.pop("child_reads", {"DP": 30, "GQ": 90, "AD": "15,15"})), Relative("Mother", "MOTHER", "UNAFFECTED", mother, facts.pop("mother_reads", READ)),
              Relative("Father", "FATHER", "UNAFFECTED", father, READ), *more)
    return CaseFacts(**{"chromosome": "20", "relatives": people, "inheritance": frozenset({"AD"}), "states": {"PM2": "PROPOSED"}, **facts})


def _found(f):
    return {r["criterion"]: r["strength"] for r in suggest(f)}


def test_new_in_the_child_is_ps2_only_with_confirmed_parents():
    assert _found(_facts(trio_status="CONSISTENT")) == {"PS2": "MODERATE"}
    assert _found(_facts(trio_status="REQUIRES_REVIEW", trio_error_rate=0.014)) == {"PM6": "SUPPORTING"}
    assert "1.4%" in " ".join(suggest(_facts(trio_status="REQUIRES_REVIEW", trio_error_rate=0.014))[0]["check"])
    assert _found(_facts(trio_status="INCONSISTENT")) == {"PM6": None}


@pytest.mark.parametrize("reads", [{"DP": 4, "GQ": 90, "AD": "4,0"}, {"DP": 30, "GQ": 5, "AD": "30,0"}, {"DP": 30, "GQ": 90, "AD": "28,2"}])
def test_a_parent_read_badly_or_with_single_reads_gives_no_strength(reads):
    assert _found(_facts(trio_status="CONSISTENT", mother_reads=reads)) == {"PM6": None}


@pytest.mark.parametrize("reads", [{"DP": 4, "GQ": 90, "AD": "2,2"}, {"DP": 30, "GQ": 5, "AD": "15,15"}, {"DP": 30, "GQ": 90, "AD": "28,2"}])
def test_a_child_read_badly_gives_no_strength(reads):
    """Most variants that look new are reading errors in the child itself (N325)."""
    assert _found(_facts(trio_status="CONSISTENT", child_reads=reads)) == {"PM6": None}


def test_an_ill_relative_without_the_variant_speaks_against_it_only_in_a_dominant_gene():
    ill = Relative("Aunt", "AUNT", "AFFECTED", "0/0", READ)
    assert "BS4" in _found(_facts("0/1", "0/1", "0/0", ill)) and "BS4" not in _found(_facts("0/1", "0/1", "0/0", ill, inheritance=frozenset({"AD", "AR"})))


def test_an_untested_parent_or_a_relative_without_a_call_says_nothing():
    assert _found(_facts(mother="./.")) == {} and _found(_facts(father=None)) == {}
    assert _found(_facts(child="1/1")) == {}                                # two copies, none in the parents: a wrong call or sample


def test_a_gene_for_recessive_disease_gives_a_new_variant_less_weight():
    assert _found(_facts(trio_status="CONSISTENT", inheritance=frozenset({"AR"}))) == {"PS2": "SUPPORTING"}


def test_second_variant_from_the_other_parent():
    recessive = dict(mother="0/1", inheritance=frozenset({"AR"}))
    other = lambda disease, side: (Neighbour("PAH c.1222C>T", disease, side),)  # noqa: E731
    assert _found(_facts(**recessive, neighbours=other("PATHOGENIC", "P"))) == {"PM3": "MODERATE"}
    assert _found(_facts(**recessive, neighbours=other("PATHOGENIC", None))) == {"PM3": "SUPPORTING"}     # not known which copy
    assert _found(_facts(**recessive, neighbours=other("LIKELY_PATHOGENIC", None))) == {}
    assert _found(_facts(**recessive, neighbours=other(None, "P"))) == {}                                 # an uncertain variant proves nothing
    assert _found(_facts(**recessive, neighbours=other("PATHOGENIC", "M"))) == {"BP2": "SUPPORTING"}      # both from the mother
    assert _found(_facts(**recessive, neighbours=other("PATHOGENIC", "P"), states={"PM2": "NOT_MET"})) == {}


def test_two_copies_and_related_parents():
    row = suggest(_facts(child="1/1", mother="0/1", father="0/1", inheritance=frozenset({"AR"})))[0]
    assert (row["criterion"], row["strength"]) == ("PM3", "SUPPORTING") and "related" in row["check"][0]
    assert _found(_facts(child="1/1", mother="0/1", father="0/0", inheritance=frozenset({"AR"}))) == {}


def test_with_one_parent_tested_the_side_is_not_known():
    f = _facts(mother="0/1", father=None, inheritance=frozenset({"AR"}), neighbours=(Neighbour("PAH c.1222C>T", "PATHOGENIC", None),))
    assert _found(f) == {"PM3": "SUPPORTING"}


def test_the_disease_in_the_family():
    ill = lambda n, gt: Relative(n, "AUNT", "AFFECTED", gt, READ)  # noqa: E731
    assert _found(_facts("0/1", "0/1", "0/0", ill("A", "0/1"), ill("B", "0/1"), ill("C", "0/1"))) == {"PP1": "SUPPORTING", "BS2": None}
    assert _found(_facts("0/1", "0/0", "0/1", ill("A", "0/0")))["BS4"] == "STRONG"
    assert "BS4" not in _found(_facts("0/1", "0/0", "0/1", ill("A", "0/0"), inheritance=frozenset({"AR"})))


def test_another_gene_and_the_findings():
    f = _facts(mother="0/1", inheritance=frozenset(), explained_by=("PAH c.1222C>T",), findings=(("Disease X", ("Seizure",), 4), ("Disease Y", ("Seizure", "Ataxia"), 4)))
    rows = {r["criterion"]: r for r in suggest(f)}
    assert rows["BP5"]["strength"] == "SUPPORTING" and rows["PP4"]["strength"] is None and rows["PP4"]["reason"].startswith("2 of 4 findings")


def test_a_decision_of_a_person_is_not_suggested_again_and_panel_rules_go_first():
    assert _found(_facts(trio_status="CONSISTENT", states={"PM2": "PROPOSED", "PS2": "REJECTED"})) == {}
    assert "expert panel" in suggest(_facts(trio_status="CONSISTENT", gene_specific_rules=True))[0]["check"][-1]


def test_every_sentence_has_its_arabic_text():
    from backend.app.reporting.arabic import translate

    ill = lambda n, gt: Relative(n, "AUNT", "AFFECTED", gt, READ)  # noqa: E731
    known = lambda side: (Neighbour("PAH c.1222C>T", "PATHOGENIC", side),)  # noqa: E731
    recessive = frozenset({"AR"})
    cases = [_facts(child_reads={"DP": 30, "GQ": 90, "AD": "28,2"}), _facts(trio_status="CONSISTENT", gene_specific_rules=True), _facts(trio_status="INCONSISTENT"), _facts(), _facts(trio_error_rate=0.014, inheritance=recessive),
             _facts(mother_reads={"DP": 3}), _facts("1/1", "0/1", "0/1", inheritance=frozenset()), _facts(mother="0/1", inheritance=recessive, neighbours=known("P")),
             _facts(mother="0/1", inheritance=recessive, neighbours=known(None)), _facts(mother="0/1", neighbours=known("P")), _facts(mother="0/1", neighbours=known("M")),
             _facts("0/1", "0/1", "0/0", ill("A", "0/1"), ill("B", "0/1"), ill("C", "0/1")), _facts("0/1", "0/1", "0/0", ill("A", "0/0")),
             _facts(explained_by=("PAH c.1222C>T",), findings=(("Disease X", ("Seizure",), 4),))]
    sentences = {text for f in cases for r in suggest(f) for text in (r["reason"], *r["check"])}
    assert len(sentences) >= 28
    assert not [s for s in sentences if translate(s) == s]


def test_one_tested_parent_can_show_that_two_variants_are_on_different_copies():
    """ClinGen SVI, PM3 v1.0, Phasing: the mother carries only the other variant, the father was not tested. It was "not known" before (N438)."""
    from backend.app.review.suggestions import other_copy

    assert other_copy({"PROBAND": "0/1", "MOTHER": "0/0"}, {"PROBAND": "0/1", "MOTHER": "0/1"}) is True
    assert other_copy({"MOTHER": "0/1"}, {"MOTHER": "0/1"}) is False
    for here, there in (({"MOTHER": "0/0"}, {"MOTHER": "0/0"}), ({"MOTHER": "1/1"}, {"MOTHER": "0/1"}), ({"MOTHER": "./."}, {"MOTHER": "0/1"}),
                        ({"MOTHER": "0/0", "FATHER": "0/1"}, {"MOTHER": "0/1", "FATHER": "0/0"})):
        assert other_copy(here, there) is None
    facts = lambda opposite: _facts(mother="0/0", father=None, inheritance=frozenset({"AR"}),  # noqa: E731
                                    neighbours=(Neighbour("PAH c.734T>C", "LIKELY_PATHOGENIC", None, opposite),))
    strength = lambda f: [r["strength"] for r in suggest(f) if r["criterion"] == "PM3"]  # noqa: E731
    assert (strength(facts(True)), strength(facts(False)), strength(facts(None))) == (["MODERATE"], [], [])
