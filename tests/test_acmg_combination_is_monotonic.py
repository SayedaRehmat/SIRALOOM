"""Stronger or additional evidence never lowers the proposed class (found by trying every combination, 31 December 2026)."""
from itertools import product

import pytest

from backend.app.acmg.engine import ACMGEngine, CriterionAssessment
from backend.app.acmg.rules import BENIGN_CRITERIA, PATHOGENIC_CRITERIA

LEVELS = ("SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG")
ORDER = {"BENIGN": -2, "LIKELY_BENIGN": -1, "VUS": 0, "LIKELY_PATHOGENIC": 1, "PATHOGENIC": 2}


def _class(direction: str, strengths) -> int:
    codes = sorted((PATHOGENIC_CRITERIA if direction == "PATHOGENIC" else BENIGN_CRITERIA) - {"BA1"})
    return abs(ORDER[ACMGEngine().classify([CriterionAssessment(c, s, direction) for c, s in zip(codes, strengths)]).classification])


@pytest.mark.parametrize("direction", ["PATHOGENIC", "BENIGN"])
def test_no_combination_is_weaker_with_stronger_evidence(direction):
    for counts in product(range(4), range(3), range(3), range(3)):
        strengths = [level for level, n in zip(LEVELS, counts) for _ in range(n)]
        if not strengths:
            continue
        now = _class(direction, strengths)
        assert _class(direction, [*strengths, "SUPPORTING"]) >= now, strengths
        for i, level in enumerate(strengths):
            if level != "VERY_STRONG":
                assert _class(direction, [*strengths[:i], LEVELS[LEVELS.index(level) + 1], *strengths[i + 1:]]) >= now, (strengths, i)


@pytest.mark.parametrize("criteria, expected", [
    ([("PVS1", "VERY_STRONG"), ("PM3", "VERY_STRONG")], "PATHOGENIC"),       # was VUS
    ([("BS1", "STRONG"), ("BP4", "MODERATE")], "LIKELY_BENIGN"),             # was VUS
    ([("BP4", "MODERATE"), ("BP7", "SUPPORTING")], "LIKELY_BENIGN"),
    ([("BS1", "STRONG"), ("BP4", "VERY_STRONG")], "BENIGN"),
    ([("BP4", "MODERATE")], "VUS"),                                          # one criterion alone fulfills no rule of the table
    ([("PVS1", "VERY_STRONG"), ("PM2", "SUPPORTING")], "LIKELY_PATHOGENIC"),
])
def test_examples(criteria, expected):
    direction = "BENIGN" if criteria[0][0].startswith("B") else "PATHOGENIC"
    assert ACMGEngine().classify([CriterionAssessment(c, s, direction) for c, s in criteria]).classification == expected
