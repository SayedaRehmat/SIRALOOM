"""Every number that decides something about a patient must name the standard behind it."""
from __future__ import annotations

import pathlib

import pytest

from backend.app.domain.laboratory_limits import (
    BY_KEY,
    GUIDELINE,
    HOUSEKEEPING,
    LABORATORY,
    LIMITS,
    default,
    unvalidated_note,
)


def test_every_limit_names_a_standard_or_a_publication():
    for one in LIMITS:
        assert one.kind in {GUIDELINE, LABORATORY, HOUSEKEEPING}, one.key
        assert len(one.source) > 30, one.key


def test_a_limit_the_laboratory_must_set_says_what_was_measured_instead():
    for one in LIMITS:
        if one.kind == LABORATORY:
            assert one.measured_on, f"{one.key} carries a default with no measurement behind it"
            assert not one.is_a_validation


def test_a_value_fixed_by_a_standard_cites_it_with_a_pmid():
    for one in LIMITS:
        if one.kind == GUIDELINE:
            assert "PMID" in one.source or "ACGS" in one.source, one.key


def test_the_note_beside_a_default_says_it_is_not_a_validation():
    assert "not a laboratory's validation" in unvalidated_note("identity.trio_error_rate")
    assert "not a laboratory's validation" not in unvalidated_note("cnv.common_frequency")


def test_the_lanes_read_their_limits_from_here_and_nothing_changed():
    """The move into one place must not have changed a single value."""
    from backend.app.chromosomes.interpret import MANY, SMALL_SHARE, WHOLE
    from backend.app.cnv.evaluate import COMMON_FREQUENCY, LARGE_PART_OF_PROTEIN, POPULATION_COVERAGE
    from backend.app.domain.sample_identity_qc import (
        AB_HET_OUTLIER_LIMIT,
        AB_HOM_ALT_LOW_LIMIT,
        AB_MIN_DEPTH,
        AB_MIN_SITES,
        FINGERPRINT_SAME_PERSON,
        TRIO_ALARM_RATE,
    )
    from backend.app.gene_copies.results import MAX_COPIES
    from backend.app.mito.evaluate import DEFAULT_MINIMUM_LEVEL, NUMT_BELOW
    from backend.app.repeats.evaluate import SHORT_READ

    assert (WHOLE, SMALL_SHARE, MANY) == (0.15, 0.20, 3)
    assert (COMMON_FREQUENCY, POPULATION_COVERAGE, LARGE_PART_OF_PROTEIN) == (0.01, 0.8, 0.1)
    assert (NUMT_BELOW, DEFAULT_MINIMUM_LEVEL) == (0.10, 0.10)
    assert (TRIO_ALARM_RATE, AB_HET_OUTLIER_LIMIT, AB_HOM_ALT_LOW_LIMIT) == (0.05, 0.12, 0.12)
    assert (AB_MIN_DEPTH, AB_MIN_SITES, FINGERPRINT_SAME_PERSON) == (20, 1000, 0.9)
    assert (MAX_COPIES, SHORT_READ) == (12, 150)


def test_the_document_holds_every_limit_of_the_code():
    page = pathlib.Path("docs/validation/LIMITS_AND_THEIR_STANDARDS.md").read_text(encoding="utf-8")
    for one in LIMITS:
        assert one.key in page, f"{one.key} is in the code and not in the document"


def test_an_unknown_key_is_refused():
    with pytest.raises(KeyError):
        default("nothing.like.this")


def test_the_chromosome_lane_lets_the_laboratory_set_the_smallest_share():
    from backend.app.domain.laboratory_policy import CHROMOSOME_NUMBER_INTERPRETATION, LaboratoryPolicyError, _validate

    clean = _validate(CHROMOSOME_NUMBER_INTERPRETATION,
                      {"enabled": True, "validation": "Dilution series of trisomy 21, 2026-12", "smallest_share": 0.3})
    assert clean["smallest_share"] == 0.3
    assert _validate(CHROMOSOME_NUMBER_INTERPRETATION, {"enabled": False})["smallest_share"] == 0.2
    with pytest.raises(LaboratoryPolicyError):
        _validate(CHROMOSOME_NUMBER_INTERPRETATION, {"enabled": False, "smallest_share": 0.8})


def test_a_higher_limit_leaves_a_small_mixture_unsettled():
    """The same file must read differently when the laboratory validated only a larger share of cells."""
    from backend.app.chromosomes.interpret import interpret
    from backend.app.chromosomes.results import parse
    from tests.test_chromosomes import _typed

    counts = parse(_typed(changes=[("21", 3, 25)]), filename="x", sample="S1", sex_chromosomes=False)
    low = [f.proposed for f in interpret(counts, smallest_share=0.2)[1]]
    high = [f.proposed for f in interpret(counts, smallest_share=0.4)[1]]
    assert low == ["PATHOGENIC"], low
    assert high == ["VUS"], high
