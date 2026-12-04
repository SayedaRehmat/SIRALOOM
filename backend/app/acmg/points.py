"""Bayesian point scale for ACMG/AMP criteria (Tavtigian et al., Hum Mutat 2020; 41:1734-1737).

The published scale assigns each met criterion points by strength and direction:

    Supporting 1, Moderate 2, Strong 4, Very strong 8   (pathogenic: +, benign: -)

and maps the sum to the five-tier classification:

    Pathogenic >= 10 | Likely pathogenic 6..9 | VUS 0..5 | Likely benign -1..-6 | Benign <= -7

BA1 (stand-alone benign) is not part of the point sum: it classifies Benign on its own,
as in ACMG/AMP 2015 and ClinGen SVI guidance. This module only implements the published
arithmetic; whether points are the governing method for a case is decided by the active
ClinGen specification (see ``combination_method``). For specifications that use the
ordinary Richards et al. rules the point summary is informational and shown alongside.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from backend.app.acmg.engine import CriterionAssessment

REFERENCE = "Tavtigian SV et al. Fitting a naturally scaled point system to the ACMG/AMP variant classification guidelines. Hum Mutat. 2020;41(10):1734-1737."

STRENGTH_POINTS = {"SUPPORTING": 1, "MODERATE": 2, "STRONG": 4, "VERY_STRONG": 8}

# (lower bound inclusive, upper bound inclusive, class)
CLASS_THRESHOLDS = (
    (10, None, "PATHOGENIC"),
    (6, 9, "LIKELY_PATHOGENIC"),
    (0, 5, "VUS"),
    (-6, -1, "LIKELY_BENIGN"),
    (None, -7, "BENIGN"),
)


@dataclass(frozen=True)
class PointSummary:
    total: int
    pathogenic_points: int
    benign_points: int
    classification: str
    standalone_benign: bool
    contributions: tuple[dict, ...]
    method: str = "TAVTIGIAN_2020_POINTS"
    reference: str = REFERENCE

    def as_dict(self) -> dict:
        return {
            "method": self.method,
            "reference": self.reference,
            "total": self.total,
            "pathogenic_points": self.pathogenic_points,
            "benign_points": self.benign_points,
            "classification": self.classification,
            "standalone_benign": self.standalone_benign,
            "contributions": list(self.contributions),
            "thresholds": {
                "PATHOGENIC": ">= 10", "LIKELY_PATHOGENIC": "6 to 9", "VUS": "0 to 5",
                "LIKELY_BENIGN": "-1 to -6", "BENIGN": "<= -7",
            },
        }


def classify_points(total: int) -> str:
    for low, high, label in CLASS_THRESHOLDS:
        if (low is None or total >= low) and (high is None or total <= high):
            return label
    raise AssertionError("point thresholds are exhaustive")


def summarize_points(assessments: Iterable[CriterionAssessment]) -> PointSummary:
    """Sum met (PROPOSED or ACCEPTED) criteria on the Tavtigian 2020 scale."""
    contributions: list[dict] = []
    pathogenic = benign = 0
    standalone = False
    for assessment in assessments:
        if assessment.status not in {"PROPOSED", "ACCEPTED", "MET"}:
            continue
        if assessment.criterion == "BA1" or assessment.strength == "STANDALONE":
            standalone = True
            contributions.append({"criterion": assessment.criterion, "strength": assessment.strength, "points": None})
            continue
        if assessment.strength not in STRENGTH_POINTS:
            raise ValueError(f"Unknown evidence strength {assessment.strength!r} for {assessment.criterion}")
        value = STRENGTH_POINTS[assessment.strength]
        direction = str(assessment.direction).upper()
        if direction.endswith("BENIGN"):
            benign -= value
            signed = -value
        elif direction.endswith("PATHOGENIC"):
            pathogenic += value
            signed = value
        else:
            raise ValueError(f"Unknown evidence direction {assessment.direction!r} for {assessment.criterion}")
        contributions.append({"criterion": assessment.criterion, "strength": assessment.strength, "points": signed})
    total = pathogenic + benign
    classification = "BENIGN" if standalone else classify_points(total)
    return PointSummary(total, pathogenic, benign, classification, standalone, tuple(contributions))
