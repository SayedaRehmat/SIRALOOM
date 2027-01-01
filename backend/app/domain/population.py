from __future__ import annotations

from math import isfinite
from numbers import Integral, Real
from typing import Any


def qualified_allele_frequency(allele_frequency: Any, allele_number: Any) -> float | None:
    """Expose AF only when its denominator is positive and AF is finite and in range."""
    if isinstance(allele_number, bool) or not isinstance(allele_number, Integral):
        return None
    if isinstance(allele_frequency, bool) or not isinstance(allele_frequency, Real):
        return None
    try:
        an = allele_number
        af = float(allele_frequency)
    except (TypeError, ValueError, OverflowError):
        return None
    if an <= 0 or not isfinite(af) or af < 0 or af > 1:
        return None
    return af


FEWEST_ALLELES = 2000    # ClinGen's number for a frequency that may speak against disease (Ghosh et al. 2018)


def may_filter(code: str, allele_count: Any, allele_number: Any) -> bool:
    """Whether a frequency may put a variant aside as too common.

    gnomAD's filtering frequency (FAF95) always may: it is the careful lower value. Where gnomAD gives none, the variant was seen
    once or in few people. One person in a group of 19 read people is then "2.6 %", and the variant disappeared from the
    list for dominant disease: 1 % of the coding variants that gnomAD lists. So a group counts only from two carriers, and a group or
    the whole only from 2,000 read alleles. Rows without numbers (older analyses, other sources) count as before.
    """
    if code == "FAF95_MAX" or allele_number is None:
        return True
    return allele_number >= FEWEST_ALLELES and (code != "GRPMAX" or allele_count is None or allele_count >= 2)
