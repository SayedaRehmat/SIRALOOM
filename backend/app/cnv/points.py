"""The ACMG/ClinGen points for copy-number variants: Riggs et al. 2020 (PMID 31690835), Tables 1 (loss) and 2 (gain).

Points are kept in hundredths, because 0.90 + 0.09 must be 0.99 and nothing else. ``low`` and ``high`` are the limits of
what may be entered for a criterion in total, over all cases or families counted for it.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

LOSS, GAIN = "LOSS", "GAIN"
FRAMEWORK = "ACMG/ClinGen CNV"
FRAMEWORK_VERSION = "2020"
REFERENCE = "Riggs et al. 2020, Genet Med 22:245-257 (PMID 31690835)"


@dataclass(frozen=True)
class Criterion:
    code: str
    section: int
    text: str
    points: int          # suggested, in hundredths; for sections 4 and 5: for one case or family
    low: int
    high: int


def _c(code: str, text: str, points: int, low: int | None = None, high: int | None = None) -> Criterion:
    """Without a range the table gives one value, and only that value may be entered."""
    return Criterion(code, int(code[0]), text, points, points if low is None else low, points if high is None else high)


_START = (
    _c("1A", "Contains protein-coding or other known functionally important elements", 0),
    _c("1B", "Contains no protein-coding or other known functionally important element", -60),
)
_CASES = (
    _c("4A", "Reported de novo cases; phenotype highly specific and relatively unique to the gene or region", 45, 0, 90),
    _c("4B", "Reported de novo cases; phenotype highly specific, not necessarily unique to the gene or region", 30, 0, 90),
    _c("4C", "Reported de novo cases; phenotype consistent but not highly specific", 15, 0, 90),
    _c("4D", "Reported cases; phenotype not consistent with the gene or region", 0, -30, 0),
    _c("4E", "Reported cases with a highly specific phenotype; inheritance unknown", 10, 0, 30),
    _c("4F", "3-4 observed segregations", 15), _c("4G", "5-6 observed segregations", 30), _c("4H", "7 or more observed segregations", 45),
    _c("4I", "Not found in an affected relative with a consistent, specific phenotype", -45, -90, 0),
    _c("4J", "Found in a relative without the specific phenotype of the reported case", -30, -90, 0),
    _c("4K", "Found in a relative without the non-specific phenotype of the reported case", -15, -30, 0),
    _c("4L", "Significantly more frequent in cases with a specific, well-defined phenotype than in controls", 45, 0, 45),
    _c("4M", "Significantly more frequent in cases with a non-specific or unknown phenotype than in controls", 30, 0, 45),
    _c("4N", "No significant difference between cases and controls", -90, -90, 0),
    _c("4O", "Overlap with common population variation", -100, -100, 0),
)


def _patient(specific_without_inheritance: int) -> tuple[Criterion, ...]:
    return (
        _c("5A", "De novo in this patient (points as in 4A-4D)", 0, -30, 45),
        _c("5B", "Specific phenotype, no family history; inherited from an apparently unaffected parent", -30, -45, 0),
        _c("5C", "Non-specific phenotype, no family history; inherited from an apparently unaffected parent", -15, -30, 0),
        _c("5D", "Segregates with a consistent phenotype in this family (points as in 4F-4H)", 0, 0, 45),
        _c("5E", "Does not segregate in this family (points as in 4I-4K)", 0, -45, 0),
        _c("5F", "Inheritance unavailable or uninformative", 0),
        _c("5G", "Inheritance unavailable; phenotype non-specific but consistent with similar cases", 10, 0, 15),
        _c("5H", "Inheritance unavailable; phenotype highly specific and consistent with similar cases", specific_without_inheritance, 0, 30),
    )


CRITERIA: dict[str, dict[str, Criterion]] = {
    LOSS: {c.code: c for c in (
        *_START,
        _c("2A", "Complete overlap of an established haploinsufficient gene or region", 100),
        _c("2B", "Partial overlap of an established haploinsufficient region", 0),
        _c("2C-1", "Partial overlap with the 5' end of an established haploinsufficient gene, coding sequence involved", 90, 45, 100),
        _c("2C-2", "Partial overlap with the 5' end of an established haploinsufficient gene, only 5' UTR involved", 0, 0, 45),
        _c("2D-1", "Partial overlap with the 3' end of an established haploinsufficient gene, only 3' UTR involved", 0),
        _c("2D-2", "Only the last exon of an established haploinsufficient gene; other pathogenic variants reported in it", 90, 45, 90),
        _c("2D-3", "Only the last exon of an established haploinsufficient gene; no other pathogenic variants reported in it", 30, 0, 45),
        _c("2D-4", "Last and further exons of an established haploinsufficient gene; nonsense-mediated decay expected", 90, 45, 100),
        _c("2E", "Both breakpoints within one established haploinsufficient gene (points by PVS1)", 90, 0, 90),
        _c("2F", "Completely contained within an established benign region", -100),
        _c("2G", "Overlaps an established benign variant but includes additional material", 0),
        _c("2H", "Two or more predictors suggest that at least one gene is haploinsufficient", 15),
        _c("3A", "0-24 protein-coding genes", 0), _c("3B", "25-34 protein-coding genes", 45), _c("3C", "35 or more protein-coding genes", 90),
        *_CASES, *_patient(30))},
    GAIN: {c.code: c for c in (
        *_START,
        _c("2A", "Complete overlap of an established triplosensitive gene or region", 100),
        _c("2B", "Partial overlap of an established triplosensitive region", 0),
        _c("2C", "Identical in gene content to an established benign gain", -100),
        _c("2D", "Smaller than an established benign gain; no protein-coding gene interrupted", -100),
        _c("2E", "Smaller than an established benign gain; a protein-coding gene may be interrupted", 0),
        _c("2F", "Larger than an established benign gain; no additional protein-coding gene", -100, -100, 0),
        _c("2G", "Overlaps an established benign gain but includes additional material", 0),
        _c("2H", "An established haploinsufficient gene is fully contained", 0),
        _c("2I", "Both breakpoints within one established haploinsufficient gene (points by PVS1)", 90, 0, 90),
        _c("2J", "One breakpoint within an established haploinsufficient gene; phenotype inconsistent or unknown", 0),
        _c("2K", "One breakpoint within an established haploinsufficient gene; phenotype highly specific for its loss", 45),
        _c("2L", "Breakpoints within genes of no established clinical significance", 0),
        _c("3A", "0-34 protein-coding genes", 0), _c("3B", "35-49 protein-coding genes", 45), _c("3C", "50 or more protein-coding genes", 90),
        *_CASES, *_patient(15))},
}
# Criteria that share one maximum in the tables ("0.90 (total)" for 4A-4C) or of which only one can be true.
_SHARED_LIMIT = (({"4A", "4B", "4C"}, 90),)
_ONE_OF = (("1A", "1B"), ("3A", "3B", "3C"), ("4F", "4G", "4H"), ("5A", "5B", "5C", "5D", "5E", "5F", "5G", "5H"))


class PointsError(ValueError):
    pass


@dataclass(frozen=True)
class Score:
    total: int                     # hundredths
    result: str
    counted: dict[str, int]        # code -> points that count
    sections: dict[int, int]

    @property
    def text(self) -> str:
        return points_text(self.total)


def points_text(hundredths: int) -> str:
    return f"{hundredths / 100:.2f}"


def hundredths(value: float | int | str) -> int:
    number = float(value) * 100
    if number != number or abs(number) > 1000 or abs(number - round(number)) > 1e-6:
        raise PointsError(f"Points are written with at most two decimals, not {value}")
    return round(number)


def classification(total: int) -> str:
    if total >= 99:
        return "PATHOGENIC"
    if total >= 90:
        return "LIKELY_PATHOGENIC"
    if total <= -99:
        return "BENIGN"
    if total <= -90:
        return "LIKELY_BENIGN"
    return "VUS"


def gene_number_criterion(kind: str, genes: int) -> str:
    second, third = (25, 35) if kind == LOSS else (35, 50)
    return "3C" if genes >= third else "3B" if genes >= second else "3A"


def score(kind: str, entries: Iterable[tuple[str, int]]) -> Score:
    """The class that follows from the entered criteria. Raises when an entry is outside the published limits.

    In section 2 the strongest pathogenic criterion counts once: several haploinsufficient genes in one deletion do not
    make it more pathogenic than pathogenic. A benign criterion of section 2 still counts against it.
    """
    table = CRITERIA[kind]
    given: dict[str, int] = {}
    for code, value in entries:
        criterion = table.get(code)
        if criterion is None:
            raise PointsError(f"{code} is not a criterion for a copy-number {kind.lower()}")
        if code in given:
            raise PointsError(f"{code} is entered twice")
        if not criterion.low <= value <= criterion.high:
            raise PointsError(f"{code} allows {points_text(criterion.low)} to {points_text(criterion.high)} points, not {points_text(value)}")
        given[code] = value
    for group in _ONE_OF:
        both = [c for c in group if c in given]
        if len(both) > 1:
            raise PointsError(f"Only one of {', '.join(both)} can be true")
    counted = dict(given)
    second = [c for c in given if table[c].section == 2 and given[c] > 0]
    for code in sorted(second, key=lambda c: (-given[c], c))[1:]:
        counted[code] = 0
    for codes, limit in _SHARED_LIMIT:
        left = limit
        for code in sorted(codes & set(counted)):
            counted[code] = min(counted[code], left)
            left -= counted[code]
    sections: dict[int, int] = {}
    for code, value in counted.items():
        sections[table[code].section] = sections.get(table[code].section, 0) + value
    total = sum(sections.values())
    return Score(total, classification(total), counted, sections)
