"""The numbers an analytical validation reports, computed the way the standards ask for them.

**Why this exists.** No laboratory may run a clinical test it has not validated, and no inspector accepts software
because its maker says it works. CAP's standards for next-generation sequencing (Aziz 2015, Arch Pathol Lab Med
139:481, PMID 25152313, doi:10.5858/arpa.2014-0250-CP) make validation, confirmatory testing and version traceability
accreditation requirements. ACMG's 2021 technical standard (Rehder 2021, Genet Med 23:1399, PMID 33927380) asks the
laboratory to validate each variant type it reports and to establish its limit of detection. AMP and CAP's standard for
bioinformatics pipelines (Roy 2018, J Mol Diagn 20:4, PMID 29154853) gives seventeen recommendations for validating and
monitoring exactly the kind of pipeline SIRALOOM is.

**The words matter.** A reference material is a comparator, not the truth of nature, so AMP and CAP's validation
guidance (Jennings 2017, J Mol Diagn 19:341, PMID 28341590, doi:10.1016/j.jmoldx.2017.01.011) asks for **positive
percentage agreement** and **positive predictive value** per variant type rather than "sensitivity" and "specificity",
and that is what SIRALOOM prints. That guidance was written for somatic oncology panels; the germline standard above is
Rehder 2021. The arithmetic of agreement is the same, and a reader who knows one knows the other.

**The interval.** A proportion of 30/30 is not certainty. Every number here carries a 95% confidence interval by the
score method of Wilson (1927), which stays inside 0 to 1 near the edges where the textbook interval does not. A
laboratory that reports 100% agreement on ten variants is reporting "somewhere above 72%", and the report says so.

Nothing in this module decides anything about a patient. It counts what a lane found against what a reference material
holds, and states the result in the form a validation report needs.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

#: Wilson's interval at 95%: the normal deviate for a two-sided 95% interval.
Z95 = 1.959963984540054

#: The fewest samples AMP and CAP ask a laboratory to validate a variant type on (Jennings 2017, PMID 28341590).
FEWEST_SAMPLES = 59


def wilson(found: int, of: int, *, z: float = Z95) -> tuple[float, float]:
    """The 95% confidence interval of a proportion by Wilson's score method. (0.0, 1.0) when nothing was counted."""
    if of <= 0:
        return (0.0, 1.0)
    if found < 0 or found > of:
        raise ValueError("A count cannot be negative or larger than the number counted")
    share = found / of
    middle = share + z * z / (2 * of)
    spread = z * math.sqrt(share * (1 - share) / of + z * z / (4 * of * of))
    divisor = 1 + z * z / of
    low, high = (middle - spread) / divisor, (middle + spread) / divisor
    # At the edges the interval reaches the edge exactly; arithmetic in binary does not, and a report must not print
    # an upper bound of 99.99999% where the mathematics gives 100%.
    return (0.0 if found == 0 else max(0.0, low), 1.0 if found == of else min(1.0, high))


def percent(share: float, *, places: int = 1) -> str:
    return f"{share * 100:.{places}f}".rstrip("0").rstrip(".") + "%"


@dataclass(frozen=True)
class Agreement:
    """What one variant type of one comparison came to.

    ``expected``: variants the reference material holds inside the regions the comparison covers.
    ``found``: of those, the ones SIRALOOM reported with the same genotype (the "true positives" of the older words).
    ``extra``: variants SIRALOOM reported that the reference material does not hold, inside those same regions.
    ``wrong_genotype``: found at the right place with the wrong genotype. Counted as missed, and named separately,
    because a laboratory must know the difference between "not seen" and "seen wrongly".
    """

    variant_type: str
    expected: int
    found: int
    extra: int = 0
    wrong_genotype: int = 0

    def __post_init__(self) -> None:
        if min(self.expected, self.found, self.extra, self.wrong_genotype) < 0:
            raise ValueError("A count cannot be negative")
        if self.found + self.wrong_genotype > self.expected:
            raise ValueError("More variants were found than the reference material holds")

    @property
    def missed(self) -> int:
        return self.expected - self.found

    @property
    def positive_agreement(self) -> float:
        """Positive percentage agreement: of what the reference holds, how much SIRALOOM reported the same way."""
        return self.found / self.expected if self.expected else 0.0

    @property
    def positive_predictive_value(self) -> float:
        """Of what SIRALOOM reported, how much the reference material also holds."""
        reported = self.found + self.extra + self.wrong_genotype
        return self.found / reported if reported else 0.0

    @property
    def agreement_interval(self) -> tuple[float, float]:
        return wilson(self.found, self.expected)

    @property
    def value_interval(self) -> tuple[float, float]:
        return wilson(self.found, self.found + self.extra + self.wrong_genotype)

    def as_dict(self) -> dict:
        low, high = self.agreement_interval
        value_low, value_high = self.value_interval
        return {
            "variant_type": self.variant_type,
            "expected": self.expected, "found": self.found, "missed": self.missed,
            "wrong_genotype": self.wrong_genotype, "extra": self.extra,
            "positive_agreement": round(self.positive_agreement, 5),
            "positive_agreement_interval": [round(low, 5), round(high, 5)],
            "positive_predictive_value": round(self.positive_predictive_value, 5),
            "positive_predictive_value_interval": [round(value_low, 5), round(value_high, 5)],
        }

    @property
    def statement(self) -> str:
        """The sentence a validation report prints, with the interval, never a bare percentage."""
        low, high = self.agreement_interval
        value_low, value_high = self.value_interval
        return (f"{self.variant_type}: positive percentage agreement "
                f"{percent(self.positive_agreement)} ({self.found} of {self.expected}; 95% CI "
                f"{percent(low)} to {percent(high)}), positive predictive value "
                f"{percent(self.positive_predictive_value)} (95% CI {percent(value_low)} to {percent(value_high)})"
                + (f", {self.wrong_genotype} with the wrong genotype" if self.wrong_genotype else ""))


@dataclass(frozen=True)
class Reproducibility:
    """The same material read again: on the same run (repeatability) or on another day (reproducibility).

    ``compared``: results that both runs reported on. ``same``: of those, the ones that agreed exactly.
    """

    kind: str                      # WITHIN_RUN | BETWEEN_RUNS | BETWEEN_OPERATORS
    compared: int
    same: int

    @property
    def share(self) -> float:
        return self.same / self.compared if self.compared else 0.0

    @property
    def interval(self) -> tuple[float, float]:
        return wilson(self.same, self.compared)

    def as_dict(self) -> dict:
        low, high = self.interval
        return {"kind": self.kind, "compared": self.compared, "same": self.same,
                "share": round(self.share, 5), "interval": [round(low, 5), round(high, 5)]}

    @property
    def statement(self) -> str:
        low, high = self.interval
        return (f"{self.kind.replace('_', ' ').lower()}: {self.same} of {self.compared} results identical "
                f"({percent(self.share)}; 95% CI {percent(low)} to {percent(high)})")


@dataclass(frozen=True)
class DetectionPoint:
    """One level of a dilution or mixture series: how often the change was seen at that level."""

    level: float                   # a share: heteroplasmy, the share of cells, the fraction of reads
    tested: int
    detected: int

    @property
    def share(self) -> float:
        return self.detected / self.tested if self.tested else 0.0

    def as_dict(self) -> dict:
        return {"level": self.level, "tested": self.tested, "detected": self.detected,
                "share": round(self.share, 5)}


def limit_of_detection(points: list[DetectionPoint], *, must_detect: float = 0.95) -> dict:
    """The lowest level at which the change was seen in at least ``must_detect`` of the replicates, and every level.

    ACMG 2021 (Rehder 2021, PMID 33927380) asks the laboratory to establish and report a limit of detection for each
    variant type; it publishes no share, so 95% of replicates is the usual convention and the laboratory may set
    another. A series with no level that reaches it has no limit of detection: the answer says so rather than guessing
    one, because reporting a limit the data does not support is the error this whole module exists to prevent.
    """
    if not points:
        return {"limit": None, "must_detect": must_detect, "levels": [],
                "statement": "No dilution or mixture series was measured, so no limit of detection is established."}
    ordered = sorted(points, key=lambda p: p.level)
    reached = [p for p in ordered if p.tested and p.share >= must_detect]
    limit = reached[0].level if reached else None
    levels = [p.as_dict() for p in ordered]
    if limit is None:
        statement = ("No level of this series was detected in at least " + percent(must_detect) +
                     " of replicates, so this material establishes no limit of detection.")
    else:
        point = reached[0]
        statement = (f"Limit of detection {percent(limit)}: detected in {point.detected} of {point.tested} replicates "
                     f"at that level, which is the lowest level that reached {percent(must_detect)}.")
    return {"limit": limit, "must_detect": must_detect, "levels": levels, "statement": statement}


def enough_samples(samples: int, *, fewest: int = FEWEST_SAMPLES) -> dict:
    """Whether the study rests on enough samples, and what to say when it does not.

    AMP and CAP (Jennings 2017, PMID 28341590) ask for at least 59 samples per variant type, the number at which
    seeing no error supports 95% agreement with 95% confidence. A smaller study is not worthless: it is a smaller
    claim, and the report must say which it is rather than let a reader assume the larger one.
    """
    low, _high = wilson(samples, samples) if samples else (0.0, 1.0)
    return {
        "samples": samples, "fewest": fewest, "enough": samples >= fewest,
        "statement": (f"{samples} sample(s) were validated, which meets the {fewest} that AMP and CAP ask for per "
                      f"variant type." if samples >= fewest else
                      f"{samples} sample(s) were validated. AMP and CAP ask for at least {fewest} per variant type "
                      f"(Jennings 2017, PMID 28341590). With no error in {samples} samples the agreement supported "
                      f"with 95% confidence is {percent(low)} or more, and the laboratory must say so in its report "
                      f"rather than claim the whole range."),
    }
