"""ClinGen SVI point systems for family-based ACMG/AMP evidence.

Implemented verbatim from the ClinGen Sequence Variant Interpretation Working
Group recommendations (https://clinicalgenome.org/working-groups/sequence-variant-interpretation/):

* de novo criteria PS2/PM6, Recommendation v1.1 (approved 18 March 2018, updated
  5 May 2021), Tables 1 and 2;
* in trans criterion PM3, Recommendation v1.0 (approved 2 May 2019), Tables 1 and 2.

The calculators only *suggest* a strength from the observations a reviewer records.
Applying a criterion stays a human decision, and a gene-specific ClinGen VCEP
specification, when one exists, takes precedence over these generic tables.
These points are NOT the Tavtigian et al. 2020 classification points.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Literal

DE_NOVO_RECOMMENDATION = "ClinGen SVI de novo (PS2/PM6) v1.1"
PM3_RECOMMENDATION = "ClinGen SVI in trans (PM3) v1.0"

# Table 2 of both recommendations: combined points -> strength.
_STRENGTH_THRESHOLDS: tuple[tuple[float, str], ...] = (
    (4.0, "VERY_STRONG"), (2.0, "STRONG"), (1.0, "MODERATE"), (0.5, "SUPPORTING"),
)
_LEVELS = ("SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG")

PhenotypicConsistency = Literal[
    "HIGHLY_SPECIFIC", "CONSISTENT_NOT_SPECIFIC", "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY", "NOT_CONSISTENT",
]
# de novo Table 1: points per proband (confirmed, unconfirmed parental relationships).
_DE_NOVO_POINTS: dict[str, tuple[float, float]] = {
    "HIGHLY_SPECIFIC": (2.0, 1.0),
    "CONSISTENT_NOT_SPECIFIC": (1.0, 0.5),
    "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY": (0.5, 0.25),
    "NOT_CONSISTENT": (0.0, 0.0),
}
_HIGH_HETEROGENEITY_MAX = 1.0  # Table 1 footnote **: maximum allowable value of 1 may contribute.


class FamilyEvidenceError(ValueError):
    pass


def _strength(points: float) -> str | None:
    for threshold, level in _STRENGTH_THRESHOLDS:
        if points >= threshold:
            return level
    return None


@dataclass(frozen=True)
class DeNovoObservation:
    proband_id: str
    phenotypic_consistency: PhenotypicConsistency
    parental_relationships_confirmed: bool
    parents_tested: bool = True


@dataclass(frozen=True)
class FamilyEvidenceSuggestion:
    criterion: str
    points: float
    strength: str | None
    recommendation: str
    notes: tuple[str, ...]
    per_observation: tuple[dict, ...]

    def as_dict(self) -> dict:
        return {
            "criterion": self.criterion, "points": self.points, "suggested_strength": self.strength,
            "recommendation": self.recommendation, "notes": list(self.notes),
            "per_observation": list(self.per_observation), "requires_reviewer_confirmation": True,
        }


def score_de_novo(
    observations: Iterable[DeNovoObservation],
    *,
    criterion: Literal["PS2", "PM6"],
    autosomal_recessive_without_second_variant: bool = False,
) -> FamilyEvidenceSuggestion:
    """Combine de novo occurrences across unrelated probands (Tables 1 and 2)."""
    if criterion not in {"PS2", "PM6"}:
        raise FamilyEvidenceError("criterion must be PS2 or PM6")
    rows: list[dict] = []
    seen: set[str] = set()
    total = 0.0
    heterogeneity_points = 0.0
    notes: list[str] = []
    for obs in observations:
        if obs.proband_id in seen:
            raise FamilyEvidenceError(f"proband {obs.proband_id} counted twice; each unrelated proband counts once")
        seen.add(obs.proband_id)
        if obs.phenotypic_consistency not in _DE_NOVO_POINTS:
            raise FamilyEvidenceError(f"unknown phenotypic consistency {obs.phenotypic_consistency!r}")
        if not obs.parents_tested:
            # "If the parents have not been tested for parentage or for the variant, no points should be awarded."
            rows.append({"proband_id": obs.proband_id, "points": 0.0, "reason": "parents not tested"})
            continue
        confirmed, unconfirmed = _DE_NOVO_POINTS[obs.phenotypic_consistency]
        points = confirmed if obs.parental_relationships_confirmed else unconfirmed
        if obs.phenotypic_consistency == "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY":
            allowed = max(0.0, _HIGH_HETEROGENEITY_MAX - heterogeneity_points)
            if points > allowed:
                notes.append("High-genetic-heterogeneity occurrences capped at 1 point in total")
            points = min(points, allowed)
            heterogeneity_points += points
        total += points
        rows.append({"proband_id": obs.proband_id, "points": points,
                     "parental_relationships": "confirmed" if obs.parental_relationships_confirmed else "unconfirmed",
                     "phenotypic_consistency": obs.phenotypic_consistency})
    if criterion == "PS2" and total and not any(r.get("parental_relationships") == "confirmed" for r in rows):
        notes.append("No proband has confirmed parental relationships: use PM6 instead of PS2")
    strength = _strength(total)
    if strength and autosomal_recessive_without_second_variant:
        index = _LEVELS.index(strength)
        strength = _LEVELS[index - 1] if index > 0 else None
        notes.append("Autosomal recessive gene without a second P/LP variant: strength decreased by one level")
    return FamilyEvidenceSuggestion(criterion, round(total, 4), strength, DE_NOVO_RECOMMENDATION,
                                    tuple(dict.fromkeys(notes)), tuple(rows))


OtherAllele = Literal["PATHOGENIC", "LIKELY_PATHOGENIC", "HOMOZYGOUS", "VUS"]


@dataclass(frozen=True)
class InTransObservation:
    proband_id: str
    other_allele: OtherAllele
    phase_confirmed: bool
    proband_affected: bool = True
    variants_meet_pm2: bool = True


_PM3_POINTS: dict[str, tuple[float, float | None]] = {
    # other allele: (confirmed in trans, phase unknown)
    "PATHOGENIC": (1.0, 0.5),
    "LIKELY_PATHOGENIC": (1.0, 0.25),
    "HOMOZYGOUS": (0.5, None),  # phase not applicable
    "VUS": (0.25, 0.0),
}
_PM3_CAPS = {"HOMOZYGOUS": 1.0, "VUS": 0.5}


def score_pm3(observations: Iterable[InTransObservation]) -> FamilyEvidenceSuggestion:
    """Combine in trans observations (PM3 Tables 1 and 2, SVI-revised definition)."""
    rows: list[dict] = []
    seen: set[str] = set()
    used = {"HOMOZYGOUS": 0.0, "VUS": 0.0}
    total = 0.0
    notes: list[str] = []
    for obs in observations:
        if obs.proband_id in seen:
            raise FamilyEvidenceError(f"proband {obs.proband_id} counted twice; each unrelated proband counts once")
        seen.add(obs.proband_id)
        if obs.other_allele not in _PM3_POINTS:
            raise FamilyEvidenceError(f"unknown other-allele category {obs.other_allele!r}")
        if not obs.proband_affected:
            rows.append({"proband_id": obs.proband_id, "points": 0.0, "reason": "PM3 applies only to affected patients"})
            continue
        if not obs.variants_meet_pm2:
            rows.append({"proband_id": obs.proband_id, "points": 0.0,
                         "reason": "both variants must be sufficiently rare (meet PM2)"})
            continue
        confirmed, unknown = _PM3_POINTS[obs.other_allele]
        points = confirmed if (obs.phase_confirmed or obs.other_allele == "HOMOZYGOUS") else (unknown or 0.0)
        cap = _PM3_CAPS.get(obs.other_allele)
        if cap is not None:
            allowed = max(0.0, cap - used[obs.other_allele])
            if points > allowed:
                notes.append(f"{obs.other_allele.title()} occurrences capped at {cap} point(s) in total")
            points = min(points, allowed)
            used[obs.other_allele] += points
        total += points
        rows.append({"proband_id": obs.proband_id, "points": points, "other_allele": obs.other_allele,
                     "phase": "confirmed in trans" if obs.phase_confirmed else "unknown"})
    notes.append("Classify the other allele without using evidence from the variant being assessed (avoid circularity)")
    return FamilyEvidenceSuggestion("PM3", round(total, 4), _strength(total), PM3_RECOMMENDATION,
                                    tuple(dict.fromkeys(notes)), tuple(rows))


# --- PP1 / BS4: co-segregation (Jarvik & Browning, Am J Hum Genet 2016;98:1077-1081) ----------------------
# Each informative meiosis in which the variant co-segregates halves the odds of chance co-segregation.
# For one family: supporting up to 1/8 (3 meioses), moderate up to 1/16 (4), strong up to 1/32 (5). Several families together need
# one meiosis less (1/4, 1/8, 1/16); this calculator counts one family, the reviewer adds the others. 3/5/7 stood here before:
# these are the numbers of one expert panel (MYH7), not of this paper.
SEGREGATION_THRESHOLDS = ((5, "STRONG"), (4, "MODERATE"), (3, "SUPPORTING"))


@dataclass(frozen=True)
class SegregationObservation:
    member_id: str
    affected: bool
    carrier: bool
    is_proband: bool = False
    obligate_carrier: bool = False


def score_segregation(observations: Iterable[SegregationObservation], *, inheritance: str = "AUTOSOMAL_DOMINANT") -> dict:
    """Suggest PP1 (co-segregation) or BS4 (non-segregation) from tested relatives. The reviewer applies it.

    Counting is the simple dominant count: each affected relative who carries the variant, beyond the proband, is
    one informative meiosis; unaffected carriers are not counted (reduced penetrance) and reported. An affected
    relative without the variant suggests BS4 — but phenocopies and genetic heterogeneity must be excluded first.
    """
    obs = list(observations)
    if not obs:
        raise FamilyEvidenceError("At least one tested relative is required")
    if inheritance != "AUTOSOMAL_DOMINANT":
        raise FamilyEvidenceError("This calculator counts dominant segregation; recessive and X-linked pedigrees need manual counting")
    relatives = [o for o in obs if not o.is_proband]
    co = [o for o in relatives if o.affected and (o.carrier or o.obligate_carrier)]
    non = [o for o in relatives if o.affected and not o.carrier and not o.obligate_carrier]
    unaffected_carriers = [o for o in relatives if not o.affected and o.carrier]
    notes = ["Jarvik & Browning 2016: each co-segregating affected relative is one informative meiosis "
             "(confirm with the pedigree; relatives in one sibship are counted correctly only if each is a separate meiosis).",
             "These steps are for one family. With a second family that also shows it, one meiosis less is enough for each step."]
    if unaffected_carriers:
        notes.append(f"{len(unaffected_carriers)} unaffected carrier(s): consider penetrance and age before applying PP1.")
    if non:
        return {"criterion": "BS4", "meioses": len(co), "suggested_strength": "STRONG", "requires_reviewer_confirmation": True,
                "recommendation": f"{len(non)} affected relative(s) do not carry the variant: BS4 may apply after phenocopies, "
                                  "genetic heterogeneity and sample identity are excluded.",
                "notes": notes, "non_segregating": [o.member_id for o in non]}
    meioses = len(co)
    strength = next((level for n, level in SEGREGATION_THRESHOLDS if meioses >= n), None)
    lod = round(meioses * math.log10(2), 2)
    return {"criterion": "PP1", "meioses": meioses, "lod": lod, "suggested_strength": strength,
            "requires_reviewer_confirmation": True,
            "recommendation": (f"{meioses} informative meioses (LOD {lod}): PP1 at {strength.lower()} strength."
                               if strength else f"{meioses} informative meioses (LOD {lod}): below the 3 needed for PP1."),
            "notes": notes}
