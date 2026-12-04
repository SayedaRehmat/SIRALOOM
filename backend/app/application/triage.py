"""Variant triage: inheritance-aware filtering and tiering of an analysed case.

Triage decides *what a scientist curates first*. It never classifies a variant and
never removes data: every analysed variant stays available in the complete report.

Published bases used (no SIRALOOM-specific scoring):

* Consequence impact: Ensembl VEP IMPACT categories for Sequence Ontology terms
  (HIGH / MODERATE / LOW / MODIFIER), as documented by Ensembl.
* Tiering: Genomics England rare-disease tiering (100,000 Genomes Project):
  Tier 1 = loss-of-function (HIGH impact) variants in panel genes consistent with the
  mode of inheritance, Tier 2 = other protein-altering (MODERATE impact) variants in
  panel genes consistent with the mode of inheritance, Tier 3 = rare protein-affecting
  variants outside the panel. Known pathogenic assertions are surfaced in Tier 1.
* Frequency: gnomAD filtering allele frequency (FAF95 maximum) when available,
  otherwise the group-maximum / global allele frequency, against laboratory-configured
  thresholds per mode of inheritance (defaults below are the laboratory's to change).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

# Ensembl VEP IMPACT for SO consequence terms (https://www.ensembl.org/info/genome/variation/prediction/predicted_data.html)
VEP_IMPACT: dict[str, str] = {
    "transcript_ablation": "HIGH", "splice_acceptor_variant": "HIGH", "splice_donor_variant": "HIGH",
    "stop_gained": "HIGH", "frameshift_variant": "HIGH", "stop_lost": "HIGH", "start_lost": "HIGH",
    "transcript_amplification": "HIGH", "feature_elongation": "HIGH", "feature_truncation": "HIGH",
    "inframe_insertion": "MODERATE", "inframe_deletion": "MODERATE", "missense_variant": "MODERATE",
    "protein_altering_variant": "MODERATE",
    "splice_donor_5th_base_variant": "LOW", "splice_region_variant": "LOW",
    "splice_donor_region_variant": "LOW", "splice_polypyrimidine_tract_variant": "LOW",
    "incomplete_terminal_codon_variant": "LOW", "start_retained_variant": "LOW",
    "stop_retained_variant": "LOW", "synonymous_variant": "LOW",
}
IMPACT_ORDER = {"HIGH": 3, "MODERATE": 2, "LOW": 1, "MODIFIER": 0}

INHERITANCE_MODELS = ("ANY", "AUTOSOMAL_DOMINANT", "AUTOSOMAL_RECESSIVE", "X_LINKED")

# Laboratory policy defaults (configurable per request / per laboratory SOP).
DEFAULT_MAX_FREQUENCY = {
    "AUTOSOMAL_DOMINANT": 0.0001,
    "X_LINKED": 0.0001,
    "AUTOSOMAL_RECESSIVE": 0.01,
    "ANY": 0.01,
}

KNOWN_PATHOGENIC = {"PATHOGENIC", "LIKELY_PATHOGENIC", "PATHOGENIC/LIKELY_PATHOGENIC"}


def consequence_impact(consequence: str | None) -> str:
    """Most severe VEP impact among a comma/ampersand separated consequence list."""
    best = "MODIFIER"
    for term in str(consequence or "").replace("&", ",").split(","):
        impact = VEP_IMPACT.get(term.strip().lower(), "MODIFIER")
        if IMPACT_ORDER[impact] > IMPACT_ORDER[best]:
            best = impact
    return best


def _is_het(zygosity: str) -> bool:
    return zygosity in {"HETEROZYGOUS", "HET"}


def _is_hom(zygosity: str) -> bool:
    return zygosity in {"HOMOZYGOUS", "HOMOZYGOUS_ALT", "HOM_ALT", "HEMIZYGOUS"}


@dataclass
class TriageRequest:
    inheritance_model: str = "ANY"
    panel_genes: frozenset[str] = frozenset()
    max_frequency: float | None = None
    include_low_impact: bool = False

    def __post_init__(self) -> None:
        if self.inheritance_model not in INHERITANCE_MODELS:
            raise ValueError(f"inheritance_model must be one of {INHERITANCE_MODELS}")
        if self.max_frequency is not None and not 0 <= self.max_frequency <= 1:
            raise ValueError("max_frequency must be between 0 and 1")

    @property
    def frequency_threshold(self) -> float:
        return self.max_frequency if self.max_frequency is not None else DEFAULT_MAX_FREQUENCY[self.inheritance_model]


@dataclass
class TriagedVariant:
    row: dict
    impact: str
    frequency: float | None
    frequency_source: str | None
    zygosity: str
    tier: str
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            **self.row, "impact": self.impact, "triage_frequency": self.frequency,
            "triage_frequency_source": self.frequency_source, "zygosity": self.zygosity,
            "tier": self.tier, "tier_reasons": self.reasons,
        }


def _frequency(populations: dict[str, object]) -> tuple[float | None, str | None]:
    for code, label in (("FAF95_MAX", "gnomAD FAF95 max"), ("GRPMAX", "gnomAD group max AF"), ("GLOBAL", "gnomAD global AF")):
        obs = populations.get(code)
        if obs is not None and getattr(obs, "availability", "AVAILABLE") == "AVAILABLE" and obs.allele_frequency is not None:
            return float(obs.allele_frequency), label
    return None, None


def triage_rows(rows: list[dict], populations: dict, sample_calls: dict, request: TriageRequest,
                phenotype_scores: dict[str, dict] | None = None, phenotype_run: dict | None = None) -> dict:
    """Pure triage over pre-loaded data (kept separate for testing)."""
    model = request.inheritance_model
    threshold = request.frequency_threshold
    panel = {g.upper() for g in request.panel_genes}

    candidates: list[TriagedVariant] = []
    for row in rows:
        variant_id = UUID(str(row["variant_id"]))
        impact = consequence_impact(str(row.get("consequence") or ""))
        call = sample_calls.get(variant_id) or {}
        zygosity = str(call.get("zygosity") or "UNKNOWN").upper()
        freq, source = _frequency(populations.get(variant_id, {}))
        reasons: list[str] = []
        known = str(row.get("clinvar_significance") or "").upper().replace(" ", "_") in KNOWN_PATHOGENIC or str(row.get("classification") or "").upper() in KNOWN_PATHOGENIC
        rare = freq is None or freq <= threshold
        if freq is None:
            reasons.append("No population frequency available (treated as rare; verify coverage)")
        elif rare:
            reasons.append(f"{source} {freq:.2e} ≤ threshold {threshold:g}")
        if not rare and not known:
            continue
        if IMPACT_ORDER[impact] < IMPACT_ORDER["MODERATE"] and not request.include_low_impact and not known:
            continue
        candidates.append(TriagedVariant(row, impact, freq, source, zygosity, "", reasons))

    # Mode-of-inheritance fit (recessive needs homozygous, or >= 2 heterozygous candidates per gene).
    het_per_gene = Counter(c.row.get("gene") for c in candidates if _is_het(c.zygosity) and c.row.get("gene"))
    triaged: list[TriagedVariant] = []
    for c in candidates:
        gene = str(c.row.get("gene") or "")
        chrom = str(c.row.get("chromosome") or "").removeprefix("chr").upper()
        fits = True
        if model == "AUTOSOMAL_DOMINANT":
            fits = _is_het(c.zygosity) and chrom not in {"X", "Y"}
        elif model == "AUTOSOMAL_RECESSIVE":
            fits = chrom not in {"X", "Y"} and (_is_hom(c.zygosity) or (_is_het(c.zygosity) and het_per_gene[gene] >= 2))
            if fits and _is_het(c.zygosity):
                c.reasons.append(f"Possible compound heterozygote: {het_per_gene[gene]} rare candidates in {gene} (phase not established)")
        elif model == "X_LINKED":
            fits = chrom == "X"
        if not fits:
            continue
        known = str(c.row.get("clinvar_significance") or "").upper().replace(" ", "_") in KNOWN_PATHOGENIC or str(c.row.get("classification") or "").upper() in KNOWN_PATHOGENIC
        in_panel = not panel or gene.upper() in panel
        if known and in_panel:
            c.tier, why = "TIER_1", "Known pathogenic/likely pathogenic assertion"
        elif c.impact == "HIGH" and in_panel:
            c.tier, why = "TIER_1", "Loss-of-function (HIGH impact) in panel gene"
        elif c.impact == "MODERATE" and in_panel:
            c.tier, why = "TIER_2", "Protein-altering (MODERATE impact) in panel gene"
        elif not in_panel and IMPACT_ORDER[c.impact] >= IMPACT_ORDER["MODERATE"]:
            c.tier, why = "TIER_3", "Rare protein-affecting variant outside the selected panel"
        else:
            c.tier, why = "UNTIERED", "Low impact (included on request)"
        c.reasons.insert(0, why)
        triaged.append(c)

    scores = phenotype_scores or {}
    for c in triaged:
        score = scores.get(str(c.row.get("gene") or "").upper())
        c.row = {**c.row, "phenotype_rank": score.get("rank") if score else None,
                 "phenotype_score": score.get("phenotype_score") if score else None,
                 "exomiser_combined_score": score.get("combined_score") if score else None}
    order = {"TIER_1": 0, "TIER_2": 1, "TIER_3": 2, "UNTIERED": 3}
    # Within a tier, Exomiser's combined score (when run) orders curation; otherwise impact and rarity.
    triaged.sort(key=lambda c: (order[c.tier], -(c.row.get("exomiser_combined_score") or 0), -IMPACT_ORDER[c.impact],
                                c.frequency if c.frequency is not None else -1))
    return {
        "basis": {
            "impact": "Ensembl VEP IMPACT categories",
            "tiering": "Genomics England rare-disease tiering (Tier 1-3)",
            "frequency": "gnomAD FAF95 max → group max → global; threshold is laboratory policy",
            "phenotype": "Exomiser combined score within tier (when a prioritisation run exists)",
        },
        "phenotype_prioritisation": phenotype_run,
        "request": {
            "inheritance_model": model, "frequency_threshold": threshold,
            "panel_genes": sorted(panel), "include_low_impact": request.include_low_impact,
        },
        "analysed_variants": len(rows),
        "tier_counts": dict(Counter(c.tier for c in triaged)),
        "variants": [c.as_dict() for c in triaged],
    }


def triage_analysis(db: Session, analysis_id: UUID, request: TriageRequest) -> dict:
    from backend.app.domain.sample_call import get_analysis_sample_calls
    from backend.app.infrastructure.db.models import PopulationObservation
    from backend.app.reporting.variant_report import build_variant_rows

    rows = build_variant_rows(db, analysis_id)
    populations: dict[UUID, dict[str, PopulationObservation]] = defaultdict(dict)
    for obs in db.scalars(select(PopulationObservation).where(PopulationObservation.analysis_id == analysis_id)).all():
        populations[obs.variant_id][obs.population_code] = obs
    from backend.app.application.phenotype_prioritisation import latest_scores_by_gene

    scores, run = latest_scores_by_gene(db, analysis_id)
    return triage_rows(rows, populations, get_analysis_sample_calls(db, analysis_id), request, scores, run)
