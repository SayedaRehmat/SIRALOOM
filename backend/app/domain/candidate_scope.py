"""Which variants of a case enter evidence collection and ACMG classification.

Laboratories annotate every called variant (consequence, population frequency) but collect
evidence for and classify only clinical candidates: variants that can affect a protein or
splicing and are not common in the population. An exome has ~50-100k variants and a genome
~5 million; classifying every intergenic or common variant is not what laboratories do (it is
reported as "not prioritised"), and at genome scale it is not feasible.

The scope is laboratory policy: the analysis configuration if it sets one, otherwise the
laboratory's active CANDIDATE_SCOPE policy, otherwise the defaults. It is recorded in step metadata:

    "candidate_scope": {"mode": "CLINICAL_CANDIDATES" | "ALL_VARIANTS",
                        "max_population_frequency": 0.05}

Defaults: CLINICAL_CANDIDATES; maximum population frequency 5% (the ACMG/AMP 2015 BA1 level:
a variant above it is benign stand-alone and needs no evidence collection). Variants with no
population observation stay in scope (absence is not evidence of being common).
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

DEFAULT_MAX_POPULATION_FREQUENCY = 0.05
# VEP terms that affect a protein or the splice machinery (HIGH/MODERATE impact, plus the
# splice-region terms VEP rates LOW but that labs review for splicing).
SPLICE_REGION_TERMS = frozenset({
    "splice_region_variant", "splice_donor_5th_base_variant", "splice_donor_region_variant",
    "splice_polypyrimidine_tract_variant",
})


@dataclass(frozen=True)
class CandidateScope:
    mode: str
    max_population_frequency: float
    variant_ids: frozenset[UUID] | None  # None: every variant is in scope
    total: int
    in_scope: int
    excluded_common: int
    excluded_consequence: int

    def includes(self, variant_id: UUID) -> bool:
        return self.variant_ids is None or variant_id in self.variant_ids

    def metadata(self) -> dict:
        return {"mode": self.mode, "max_population_frequency": self.max_population_frequency,
                "total_variants": self.total, "in_scope": self.in_scope,
                "excluded_common": self.excluded_common,
                "excluded_non_coding_non_splice": self.excluded_consequence}


def scope_policy(configuration: dict | None) -> tuple[str, float]:
    raw = (configuration or {}).get("candidate_scope") or {}
    mode = str(raw.get("mode") or "CLINICAL_CANDIDATES").upper()
    if mode not in {"CLINICAL_CANDIDATES", "ALL_VARIANTS"}:
        raise ValueError(f"Unsupported candidate scope mode {mode!r}")
    threshold = float(raw.get("max_population_frequency", DEFAULT_MAX_POPULATION_FREQUENCY))
    if not 0.0 < threshold <= 1.0:
        raise ValueError("candidate_scope.max_population_frequency must be in (0, 1]")
    return mode, threshold


def effective_scope_configuration(db, analysis) -> dict:
    configuration = analysis.configuration or {}
    if configuration.get("candidate_scope"):
        return configuration
    from backend.app.domain.laboratory_policy import CANDIDATE_SCOPE, active_policy

    case = getattr(analysis, "case", None)
    organization_id = getattr(case, "organization_id", None)
    if organization_id is None:
        from backend.app.infrastructure.db.models import Case

        case = db.get(Case, analysis.case_id)
        organization_id = getattr(case, "organization_id", None)
    policy = active_policy(db, organization_id, CANDIDATE_SCOPE) if organization_id else None
    return {"candidate_scope": policy.value} if policy is not None else configuration


def _consequence_qualifies(effect: str) -> bool:
    from backend.app.application.triage import IMPACT_ORDER, consequence_impact

    terms = {t.strip().lower() for t in str(effect or "").replace("&", ",").split(",") if t.strip()}
    if not terms:
        return True  # consequence unknown: cannot be ruled out
    if terms & SPLICE_REGION_TERMS:
        return True
    return IMPACT_ORDER[consequence_impact(effect)] >= IMPACT_ORDER["MODERATE"]


def compute_candidate_scope(db, analysis) -> CandidateScope:
    """Stream the analysis' annotations and population data; never loads every payload at once."""
    from sqlalchemy import select

    from backend.app.infrastructure.db.models import Annotation, PopulationObservation

    mode, threshold = scope_policy(effective_scope_configuration(db, analysis))
    frequency: dict[UUID, float] = {}
    order = {"FAF95_MAX": 0, "GRPMAX": 1, "GLOBAL": 2}
    best: dict[UUID, int] = {}
    for vid, code, availability, af in db.execute(select(
        PopulationObservation.variant_id, PopulationObservation.population_code,
        PopulationObservation.availability, PopulationObservation.allele_frequency,
    ).where(PopulationObservation.analysis_id == analysis.id)):
        if code not in order or availability != "AVAILABLE" or af is None:
            continue
        if vid not in best or order[code] < best[vid]:
            best[vid], frequency[vid] = order[code], float(af)

    seen: set[UUID] = set()
    in_scope: set[UUID] = set()
    common = consequence = 0
    stream = db.execute(
        select(Annotation.variant_id, Annotation.payload).where(Annotation.analysis_id == analysis.id)
        .execution_options(yield_per=200)
    )
    for vid, payload in stream:
        if vid in seen:
            continue
        seen.add(vid)
        if mode == "ALL_VARIANTS":
            continue
        normalized = (payload or {}).get("normalized") or {}
        effect = normalized.get("effect") or normalized.get("consequence") or normalized.get("most_severe_consequence") or ""
        if not _consequence_qualifies(str(effect)):
            consequence += 1
            continue
        af = frequency.get(vid)
        if af is not None and af > threshold:
            common += 1
            continue
        in_scope.add(vid)
    if mode == "ALL_VARIANTS":
        return CandidateScope(mode, threshold, None, len(seen), len(seen), 0, 0)
    return CandidateScope(mode, threshold, frozenset(in_scope), len(seen), len(in_scope), common, consequence)
