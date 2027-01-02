"""Variant triage: inheritance-aware filtering and tiering of an analyzed case.

Triage decides *what a scientist curates first*. It never classifies a variant and
never removes data: every analyzed variant stays available in the complete report.

Published bases used (no SIRALOOM-specific scoring):

* Consequence impact: Ensembl VEP IMPACT categories for Sequence Ontology terms
  (HIGH / MODERATE / LOW / MODIFIER), as documented by Ensembl.
* Tiering: Genomics England rare-disease tiering (100,000 Genomes Project):
  Tier 1 = loss-of-function (HIGH impact) variants in panel genes consistent with the
  mode of inheritance, Tier 2 = other protein-altering (MODERATE impact) variants in
  panel genes consistent with the mode of inheritance, Tier 3 = rare protein-affecting
  variants outside the panel. Known pathogenic assertions are surfaced in Tier 1.
  SIRALOOM adds variants beside a splice site (rated LOW by VEP) to Tier 2, or Tier 3 outside the panel.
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

from backend.app.domain.gene_names import official
from backend.app.domain.homozygosity import stretch_note
from backend.app.domain.read_support import ReadLimits
from backend.app.domain.secondary_findings import note as secondary_finding_note
from backend.app.domain.candidate_scope import in_disease_rna, why_candidate
from backend.app.reporting.variant_report import is_known_pathogenic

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
    """Most severe VEP impact among a comma/ampersand separated consequence list.

    On a transcript that makes no protein (a pseudogene, a non-coding RNA), VEP still rates a splice site HIGH. No protein
    is lost there, so for curation it counts as LOW: seen on screen above the patient's real splice variant.
    """
    if "non_coding_transcript" in str(consequence or "").lower():
        return "LOW"
    best = "MODIFIER"
    for term in str(consequence or "").replace("&", ",").split(","):
        impact = VEP_IMPACT.get(term.strip().lower(), "MODIFIER")
        if IMPACT_ORDER[impact] > IMPACT_ORDER[best]:
            best = impact
    return best


# VEP rates these LOW, yet they cause disease by changing splicing (BBS1 c.1110+3G>A). The polypyrimidine tract is left
# to the splicing predictor: it is long and most changes in it do nothing.
NEAR_SPLICE_TERMS = frozenset({"splice_donor_5th_base_variant", "splice_donor_region_variant", "splice_region_variant"})


def near_splice_site(consequence: object) -> bool:
    terms = {term.strip().lower() for term in str(consequence or "").replace("&", ",").split(",")}
    return bool(terms & NEAR_SPLICE_TERMS) and not any(term.startswith("non_coding_transcript") for term in terms)


TWO_CHANGES = "MULTIPLE_ALTERNATE_ALLELES"     # GT 1/2: one copy with this change, the other copy with another one


def _is_het(zygosity: str) -> bool:
    """One copy carries the change."""
    return zygosity in {"HETEROZYGOUS", "HET", TWO_CHANGES}


def _is_hom(zygosity: str) -> bool:
    # Every copy carries the change. HOMOZYGOUS_ALTERNATE and HAPLOID_ALTERNATE (e.g. a male's non-PAR chrX call
    # from DRAGEN) are the values the VCF extractor emits (backend.app.domain.vcf._zygosity).
    return zygosity in {"HOMOZYGOUS", "HOMOZYGOUS_ALT", "HOM_ALT", "HEMIZYGOUS", "HOMOZYGOUS_ALTERNATE",
                        "HAPLOID_ALTERNATE"}


_ALT_RE = __import__("re").compile(r"[/|]")


def _carries_alt(genotype: str | None) -> bool | None:
    """True if a VCF GT carries a non-reference allele, False if every copy was read without one, None if not known.

    A half-read ``0/.`` was taken as "does not carry it": a variant looked new in the child, or from the other parent."""
    gt = str(genotype or "").strip()
    if not gt or gt in {".", "./.", ".|."}:
        return None
    alleles = [a for a in _ALT_RE.split(gt) if a]
    if any(a not in {"0", "."} for a in alleles):
        return True
    return None if not alleles or "." in alleles else False


def parental_origin(mother_genotype: str | None, father_genotype: str | None) -> str:
    """Origin of a proband's heterozygous allele from the parents' genotypes (Mendelian transmission).

    MATERNAL / PATERNAL when exactly one parent carries the allele; DE_NOVO_CANDIDATE
    when both parents are tested and homozygous reference (still needs confirmed
    parentage and orthogonal confirmation before PS2/PM6); AMBIGUOUS when both carry
    it; UNKNOWN when either parent was not tested.
    """
    mother, father = _carries_alt(mother_genotype), _carries_alt(father_genotype)
    if mother is True and father is False:
        return "MATERNAL"
    if father is True and mother is False:
        return "PATERNAL"
    if mother is False and father is False:
        return "DE_NOVO_CANDIDATE"
    if mother is True and father is True:
        return "AMBIGUOUS"
    if mother is True or father is True:
        # One parent carries it, the other is untested: SVI PM3 allows phasing from one parent
        # only for the *other* variant's origin, so keep this explicit.
        return "MATERNAL_ONE_PARENT_TESTED" if mother is True else "PATERNAL_ONE_PARENT_TESTED"
    return "UNKNOWN"


def origin_with_reads(mother_genotype: str | None, father_genotype: str | None, mother_reads: dict | None, father_reads: dict | None,
                      limits: ReadLimits = ReadLimits()) -> str:
    """The same, but "new in the child" only when both parents were read well: three reads without the variant prove nothing."""
    from backend.app.domain.read_support import reference_read_well

    origin = parental_origin(mother_genotype, father_genotype)
    if origin == "DE_NOVO_CANDIDATE" and not (reference_read_well(mother_genotype, mother_reads, limits)
                                              and reference_read_well(father_genotype, father_reads, limits)):
        return "NOT_SEEN_PARENT_UNCLEAR"
    return origin


def _origin_side(origin: str | None) -> str | None:
    """The parent an allele came from, only when both were tested: with one parent tested it can still come from the other one."""
    return {"MATERNAL": "M", "PATERNAL": "P"}.get(str(origin))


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
    from backend.app.domain.population import may_filter

    for code, label in (("FAF95_MAX", "gnomAD FAF95 max"), ("GRPMAX", "gnomAD group max AF"), ("GLOBAL", "gnomAD global AF")):
        obs = populations.get(code)
        if obs is not None and getattr(obs, "availability", "AVAILABLE") == "AVAILABLE" and obs.allele_frequency is not None \
                and may_filter(code, getattr(obs, "allele_count", None), getattr(obs, "allele_number", None)):
            return float(obs.allele_frequency), label
    return None, None


def _gene_for_case_panel(row: dict, panel: set[str]) -> dict:
    """At overlapping loci, show the case-panel gene when VEP's preferred transcript is another gene's."""
    gene = str(row.get("gene") or "").upper()
    if not panel or not gene or gene in panel:
        return row
    matches = [a for a in row.get("gene_alternatives") or [] if str(a.get("gene") or "").upper() in panel]
    if len(matches) != 1:
        return row
    choice = matches[0]
    return {
        **row, "gene": choice["gene"], "transcript": choice.get("transcript") or "",
        "consequence": choice.get("consequence") or "", "protein_change": choice.get("protein_change") or "",
        "gene_selection": {"status": "SELECTED_BY_CASE_PANEL", "annotation_gene": row.get("gene"),
                           "annotation_transcript": row.get("transcript")},
    }


def _gene_for_phenotype(row: dict, scores: dict[str, dict]) -> dict:
    """One variant can damage two genes equally (UGT2A1 and UGT2A2, 4:69589587 G>A): show the one that fits the patient better."""
    from backend.app.domain.consequence_severity import severity

    def fit(gene: object) -> float:
        value = (scores.get(official(gene)) or {}).get("phenotype_score")
        return float(value) if value is not None else -1.0
    if not scores or row.get("gene_selection"):
        return row
    own = severity(str(row.get("consequence") or "").replace("&", ",").split(","), row.get("gene"))[0]
    equal = [a for a in row.get("gene_alternatives") or []
             if severity(str(a.get("consequence") or "").split(","), a.get("gene"))[0] == own >= IMPACT_ORDER["MODERATE"]]
    choice = max(equal, key=lambda a: fit(a.get("gene")), default=None)
    if choice is None or fit(choice["gene"]) <= fit(row.get("gene")):
        return row
    return {
        **row, "gene": choice["gene"], "transcript": choice.get("transcript") or "",
        "consequence": choice.get("consequence") or "", "protein_change": choice.get("protein_change") or "",
        "gene_selection": {"status": "SELECTED_BY_PHENOTYPE", "annotation_gene": row.get("gene"),
                           "annotation_transcript": row.get("transcript")},
    }


def _unproven_effect(row: dict) -> bool:
    """In the list only because of an untranslated region or a transcript other than the main one."""
    return bool(row.get("utr_chosen") or row.get("other_transcript")) and not row.get("splice_score") \
        and IMPACT_ORDER[consequence_impact(str(row.get("consequence") or ""))] < IMPACT_ORDER["MODERATE"]


def _also_damaged(row: dict) -> list[str]:
    """The other genes this variant changes too: a reviewer must not have to discover them."""
    from backend.app.domain.consequence_severity import severity

    return [f"Also changes {a['gene']} ({str(a.get('consequence') or '').split(',')[0].replace('_', ' ')})"
            for a in row.get("gene_alternatives") or []
            if a.get("gene") != row.get("gene") and severity(str(a.get("consequence") or "").split(","), a.get("gene"))[0] >= IMPACT_ORDER["MODERATE"]]


def triage_rows(rows: list[dict], populations: dict, sample_calls: dict, request: TriageRequest,
                phenotype_scores: dict[str, dict] | None = None, phenotype_run: dict | None = None,
                parental_origins: dict[str, str] | None = None, relatives: dict[str, list[dict]] | None = None,
                parentage_doubtful: bool = False, read_together: dict[str, list[str]] | None = None,
                read_limits: ReadLimits = ReadLimits(), identical_stretches: list[dict] | None = None) -> dict:
    """Pure triage over pre-loaded data (kept separate for testing)."""
    from backend.app.application.family_fit import compound_fit, impossible_homozygote, single_variant_fit
    from backend.app.domain.read_support import read_support
    from backend.app.domain.repeated_regions import NOTE, in_repeated_region

    relatives = relatives or {}
    model = request.inheritance_model
    threshold = request.frequency_threshold
    panel = {g.upper() for g in request.panel_genes}

    scores = {official(gene): value for gene, value in (phenotype_scores or {}).items()}
    candidates: list[TriagedVariant] = []
    no_call = 0  # no genotype for the patient here (common in a merged family file): not a finding, but counted
    for row in rows:
        row = _gene_for_phenotype(_gene_for_case_panel(row, panel), scores)
        variant_id = UUID(str(row["variant_id"]))
        impact = consequence_impact(str(row.get("consequence") or ""))
        if in_disease_rna(str(row.get("consequence") or ""), [row.get("gene")]):
            impact = "MODERATE"
        together = (read_together or {}).get(str(row["variant_id"]), ())
        # Harmless by its own consequence, but not by a splicing prediction or together with its neighbour.
        near_splice = (impact == "LOW" and near_splice_site(row.get("consequence"))) or bool(
            row.get("splice_score") or together or row.get("other_transcript") or row.get("rna_promoter") or row.get("utr_chosen"))
        call = sample_calls.get(variant_id) or {}
        zygosity = str(call.get("zygosity") or "UNKNOWN").upper()
        freq, source = _frequency(populations.get(variant_id, {}))
        reasons: list[str] = []
        if row.get("gene_selection"):
            for_what = "case panel" if row["gene_selection"]["status"] == "SELECTED_BY_CASE_PANEL" else "patient's findings"
            reasons.append(f"Overlapping genes: {row['gene']} shown for the {for_what} "
                           f"(annotation's preferred transcript is in {row['gene_selection']['annotation_gene']})")
        else:
            reasons.extend(_also_damaged(row))
        known = is_known_pathogenic(row.get("clinvar_significance")) or str(row.get("classification") or "").upper() in KNOWN_PATHOGENIC
        rare = freq is None or freq <= threshold
        if freq is None:
            reasons.append("No population frequency available (treated as rare; verify coverage)")
        elif rare:
            reasons.append(f"{source} {freq:.2e} ≤ threshold {threshold:g}")
        if not rare and not known:
            continue
        if IMPACT_ORDER[impact] < IMPACT_ORDER["MODERATE"] and not request.include_low_impact and not known and not near_splice:
            continue
        if zygosity in {"HOMOZYGOUS_REFERENCE", "REFERENCE_CALL"}:
            continue
        if zygosity == "NO_CALL":
            no_call += 1
            if not known:
                continue
            reasons.append("The patient has no genotype call at this known disease variant: check the reads")
        stretch = stretch_note(identical_stretches or [], row.get("chromosome"), row.get("position")) if _is_hom(zygosity) else None
        if stretch:
            reasons.append(stretch)
        support = read_support(call, read_limits)
        if support:
            row = {**row, "read_support": support}
        checks = list(support["notes"]) if support else []
        if in_repeated_region(row.get("genome_build"), row.get("chromosome"), row.get("position"), row.get("reference")):
            checks.append(NOTE)
        checks.extend(together)
        listed = secondary_finding_note(row.get("gene"), known_pathogenic=known, shortens_protein=IMPACT_ORDER[impact] >= IMPACT_ORDER["HIGH"])
        if listed:
            checks.append(listed)
        if checks:
            row = {**row, "check_first": checks}  # also shown in the ranked list: the call itself may be wrong
            reasons.extend(checks)
        candidates.append(TriagedVariant(row, impact, freq, source, zygosity, "", reasons))

    # Parental origin of each candidate when parents' genotypes were recorded (trio analysis).
    origins = parental_origins or {}
    for c in candidates:
        origin = origins.get(str(c.row["variant_id"]))
        if origin:
            c.row = {**c.row, "parental_origin": origin}
    # Mode-of-inheritance fit (recessive needs homozygous, or >= 2 heterozygous candidates per gene).
    het_per_gene = Counter(c.row.get("gene") for c in candidates
                           if (_is_het(c.zygosity) or c.zygosity == "PARTIAL_CALL") and c.row.get("gene"))
    sides_per_gene: dict[str, set[str]] = defaultdict(set)
    likely_sides: dict[str, set[str]] = defaultdict(set)
    for c in candidates:
        side = _origin_side(c.row.get("parental_origin"))
        if side and _is_het(c.zygosity) and c.row.get("gene"):
            sides_per_gene[str(c.row["gene"])].add(side)
            if not _unproven_effect(c.row):
                likely_sides[str(c.row["gene"])].add(side)
    triaged: list[TriagedVariant] = []
    for c in candidates:
        gene = str(c.row.get("gene") or "")
        chrom = str(c.row.get("chromosome") or "").removeprefix("chr").upper()
        fits = True
        if model == "AUTOSOMAL_DOMINANT":
            # Two different changes at one place (GT 1/2): the patient has one copy of each.
            fits = (_is_het(c.zygosity) or c.zygosity == "PARTIAL_CALL") and chrom not in {"X", "Y"}
            if fits and c.row.get("parental_origin") == "DE_NOVO_CANDIDATE" and not parentage_doubtful:
                c.reasons.append("Absent from both tested parents: de novo candidate (confirm parentage and the variant before PS2/PM6)")
        elif model == "AUTOSOMAL_RECESSIVE":
            fits = chrom not in {"X", "Y"} and (_is_hom(c.zygosity) or c.zygosity == "PARTIAL_CALL" or (_is_het(c.zygosity) and het_per_gene[gene] >= 2))
            other_change = c.zygosity == TWO_CHANGES and (
                "The other copy has a different change at this place that is not in this list (common, or a kind that SIRALOOM does not interpret): check it")
            if not fits and other_change and chrom not in {"X", "Y"}:
                fits = True      # a large deletion on the other copy would make it both copies: only the reads can tell
                c.reasons.append(other_change)
            elif fits and _is_het(c.zygosity):
                sides = sides_per_gene.get(gene, set())
                side = _origin_side(c.row.get("parental_origin"))
                if sides == {"M", "P"} and side and likely_sides.get(gene) != {"M", "P"}:
                    # Most genes carry a harmless change in an untranslated end: such a pair proves nothing by itself.
                    c.reasons.append(f"Pair in {gene} from both parents, but one of the two has no proven effect "
                                     "(untranslated region or another transcript)")
                elif sides == {"M", "P"} and side:
                    c.reasons.append(f"Compound heterozygote in trans in {gene}: maternal and paternal alleles confirmed from parental genotypes")
                    c.row = {**c.row, "compound_heterozygous_phase": "IN_TRANS"}
                elif c.zygosity == TWO_CHANGES and any(
                    o is not c and o.zygosity == TWO_CHANGES and str(o.row.get("gene") or "") == gene
                    and (o.row.get("chromosome"), o.row.get("position")) == (c.row.get("chromosome"), c.row.get("position")) for o in candidates
                ):
                    c.reasons.append(f"Two different changes at the same place in {gene}: one on each copy")
                elif side and len(sides) == 1 and het_per_gene[gene] >= 2 and all(
                    _origin_side(o.row.get("parental_origin")) for o in candidates
                    if str(o.row.get("gene") or "") == gene and _is_het(o.zygosity)
                ):
                    # Every rare het allele in the gene came from the same parent: in cis, not a compound het.
                    fits = bool(other_change)
                    if other_change:
                        c.reasons.append(other_change)
                else:
                    c.reasons.append(f"Possible compound heterozygote: {het_per_gene[gene]} rare candidates in {gene} (phase not established)")
                    c.row = {**c.row, "compound_heterozygous_phase": "UNKNOWN"}
        elif model == "X_LINKED":
            fits = chrom == "X"
        if not fits:
            continue
        if c.zygosity == "PARTIAL_CALL":
            # GT ./1: carried, but the list for dominant or recessive disease left it out without a word.
            c.reasons.append("The file gives only one of the patient's two copies here; the other can be the same, normal or deleted: check the reads")
        family = relatives.get(str(c.row["variant_id"])) or []
        verdict, notes = None, []
        if c.row.get("compound_heterozygous_phase") == "IN_TRANS" and model == "AUTOSOMAL_RECESSIVE":
            side = _origin_side(c.row.get("parental_origin"))
            same_gene = [o for o in candidates if str(o.row.get("gene") or "") == gene and _is_het(o.zygosity)]
            verdict, notes = compound_fit(
                [relatives.get(str(o.row["variant_id"])) or [] for o in same_gene if _origin_side(o.row.get("parental_origin")) == side],
                [relatives.get(str(o.row["variant_id"])) or [] for o in same_gene if _origin_side(o.row.get("parental_origin")) not in {side, None}])
        elif model != "ANY" and not (model == "AUTOSOMAL_RECESSIVE" and _is_het(c.zygosity)):
            verdict, notes = single_variant_fit(model, c.zygosity, family)
        impossible = impossible_homozygote(c.zygosity, chrom, family)
        if verdict:
            c.row = {**c.row, "family_fit": verdict}
        c.reasons.extend(notes)
        if impossible:
            c.reasons.append(impossible)
        known = is_known_pathogenic(c.row.get("clinvar_significance")) or str(c.row.get("classification") or "").upper() in KNOWN_PATHOGENIC
        in_panel = not panel or gene.upper() in panel
        if known and in_panel:
            c.tier, why = "TIER_1", "Known pathogenic/likely pathogenic assertion"
        elif c.impact == "HIGH" and in_panel:
            c.tier, why = "TIER_1", "Loss-of-function (HIGH impact)" + (" in panel gene" if panel else "")
        elif in_disease_rna(str(c.row.get("consequence") or ""), [gene]):
            c.tier, why = ("TIER_2" if in_panel else "TIER_3"), "Changes the RNA of a gene that causes disease through its RNA"
        elif c.impact == "MODERATE" and in_panel:
            c.tier, why = "TIER_2", "Protein-altering (MODERATE impact)" + (" in panel gene" if panel else "")
        elif c.row.get("splice_score"):
            c.tier, why = ("TIER_2" if in_panel else "TIER_3"), why_candidate(c.row, "splice_score")
        elif IMPACT_ORDER[c.impact] < IMPACT_ORDER["MODERATE"] and str(c.row["variant_id"]) in (read_together or {}):
            c.tier, why = ("TIER_2" if in_panel else "TIER_3"), "Changes the protein together with the variant beside it"
        elif c.row.get("utr_chosen"):
            c.tier, why = "TIER_3", "In an untranslated region of the gene (your laboratory includes these)"
        elif c.row.get("rna_promoter"):
            c.tier, why = ("TIER_2" if in_panel else "TIER_3"), why_candidate(c.row, "rna_promoter")
        elif IMPACT_ORDER[c.impact] < IMPACT_ORDER["MODERATE"] and c.row.get("other_transcript"):
            c.tier, why = "TIER_3", why_candidate(c.row, "other_transcript")
        elif c.impact == "LOW" and near_splice_site(c.row.get("consequence")):
            c.tier, why = ("TIER_2" if in_panel else "TIER_3"), "Near a splice site: it may change splicing (check a splicing prediction or RNA)"
        elif not in_panel and IMPACT_ORDER[c.impact] >= IMPACT_ORDER["MODERATE"]:
            c.tier, why = "TIER_3", "Rare protein-affecting variant outside the selected panel"
        else:
            c.tier, why = "UNTIERED", "Low impact (included on request)"
        c.reasons.insert(0, why)
        triaged.append(c)

    for c in triaged:
        score = scores.get(official(str(c.row.get("gene") or "")))
        c.row = {**c.row, "phenotype_rank": score.get("rank") if score else None,
                 "phenotype_score": score.get("phenotype_score") if score else None,
                 "exomiser_combined_score": score.get("combined_score") if score else None,
                 "exomiser_moi": score.get("mode_of_inheritance") if score else None}
    order = {"TIER_1": 0, "TIER_2": 1, "TIER_3": 2, "UNTIERED": 3}
    # Within a tier Exomiser's rank decides. Without it: known disease variants, VEP's impact, rarity. No points of SIRALOOM's own.
    def is_known(c: TriagedVariant) -> bool:
        return is_known_pathogenic(c.row.get("clinvar_significance")) or str(c.row.get("classification") or "").upper() in KNOWN_PATHOGENIC

    triaged.sort(key=lambda c: (order[c.tier], c.row.get("phenotype_rank") or float("inf"), not is_known(c), -IMPACT_ORDER[c.impact],
                                c.frequency if c.frequency is not None else -1))
    return {
        "basis": {
            "impact": "Ensembl VEP IMPACT categories",
            "tiering": "Genomics England rare-disease tiering (Tier 1-3)",
            "frequency": "gnomAD FAF95 max → group max → global; threshold is laboratory policy",
            "phenotype": "Exomiser rank within tier (when a prioritization run exists)",
            "phase": "Parental origin from recorded mother/father genotypes (Mendelian transmission)",
        },
        "phenotype_prioritisation": phenotype_run,
        "request": {
            "inheritance_model": model, "frequency_threshold": threshold,
            "panel_genes": sorted(panel), "include_low_impact": request.include_low_impact,
        },
        "parentage_doubtful": parentage_doubtful,
        "analysed_variants": len(rows),
        "no_call_variants": no_call,
        "tier_counts": dict(Counter(c.tier for c in triaged)),
        "variants": [c.as_dict() for c in triaged],
    }


# Up to here every variant is looked at when the request asks for more than the clinical candidates (low impact, or a
# frequency above the laboratory's candidate limit). Otherwise only what can reach a tier is read: reading all 14,000
# variants of one chromosome segment for the diagnosis list took half a minute, an exome would take several.
TRIAGE_ALL_VARIANTS_LIMIT = 300_000


def _analysed_total(db: Session, analysis_id: UUID) -> int:
    from sqlalchemy import func

    from backend.app.infrastructure.db.models import AnalysisPartition

    return int(db.scalar(select(func.coalesce(func.sum(AnalysisPartition.variant_count), 0)).where(
        AnalysisPartition.analysis_id == analysis_id, AnalysisPartition.step_id == "normalize")) or 0)


def _triage_selection(db: Session, analysis_id: UUID, request: TriageRequest) -> set[UUID] | None:
    """The variants triage can place in a tier: the clinical candidates and those already classified.

    Building a row for each of five million variants to discard nearly all of them exhausted the API's memory.
    """
    from backend.app.domain.candidate_scope import compute_candidate_scope
    from backend.app.infrastructure.db.models import Analysis, Classification

    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return None
    total = _analysed_total(db, analysis_id)
    scope = compute_candidate_scope(db, analysis)
    if scope.variant_ids is None or not total:
        return None
    wider = request.include_low_impact or request.frequency_threshold > scope.max_population_frequency
    if wider and total <= TRIAGE_ALL_VARIANTS_LIMIT:
        return None
    return set(scope.variant_ids) | set(db.scalars(select(Classification.variant_id).where(
        Classification.analysis_id == analysis_id)))


def large_analysis_selection(db: Session, analysis_id: UUID) -> set[UUID] | None:
    """The variants whose family genotypes are kept in a genome; None when all are kept."""
    if _analysed_total(db, analysis_id) <= TRIAGE_ALL_VARIANTS_LIMIT:
        return None
    return _triage_selection(db, analysis_id, TriageRequest())


def triage_analysis(db: Session, analysis_id: UUID, request: TriageRequest) -> dict:
    return triage_requests(db, analysis_id, [request])[0]


def triage_requests(db: Session, analysis_id: UUID, requests: list[TriageRequest]) -> list[dict]:
    """Triage for several inheritance models; the case is read once."""
    from backend.app.domain.sample_call import get_analysis_sample_calls
    from backend.app.infrastructure.db.models import PopulationObservation
    from backend.app.reporting.variant_report import _only, build_variant_rows

    selections = [_triage_selection(db, analysis_id, request) for request in requests]
    selection = None if any(s is None for s in selections) else set().union(*selections)
    rows = build_variant_rows(db, analysis_id, selection, ids_from_manifest=selection is not None)
    populations: dict[UUID, dict[str, PopulationObservation]] = defaultdict(dict)
    # Only the columns triage reads: ORM objects for every observation of an exome-scale case
    # cost hundreds of MB in the API process.
    for obs in db.execute(select(
        PopulationObservation.variant_id, PopulationObservation.population_code,
        PopulationObservation.availability, PopulationObservation.allele_frequency,
        PopulationObservation.allele_count, PopulationObservation.allele_number,
    ).where(PopulationObservation.analysis_id == analysis_id,
            *_only(PopulationObservation.variant_id, selection))).all():
        populations[obs.variant_id][obs.population_code] = obs
    from backend.app.application.phenotype_prioritisation import latest_scores_by_gene

    scores, run = latest_scores_by_gene(db, analysis_id)
    relatives = analysis_relative_calls(db, analysis_id)
    parents = _parents_of(relatives)
    doubtful = parentage_doubtful(db, analysis_id)
    calls = get_analysis_sample_calls(db, analysis_id, selection)
    from backend.app.domain.neighbour_variants import read_together
    from backend.app.domain.read_support import laboratory_read_limits

    from backend.app.domain.homozygosity import patient_stretches

    limits, stretches = laboratory_read_limits(db, analysis_id), patient_stretches(db, analysis_id)

    together = {str(k): [e.statement for e in v] for k, v in read_together(db, analysis_id).items()}
    analysed = _analysed_total(db, analysis_id) or len(rows)
    from backend.app.domain.family_genotypes import family_import_state

    from backend.app.application.case_followups import family_results_pending

    family_state = "PENDING" if family_results_pending(db, analysis_id) else family_import_state(db, analysis_id).get("status")
    merged_file = bool(parents) and bool(family_import_state(db, analysis_id).get("merged_file"))
    results = []
    for request in requests:
        result = triage_rows(rows, populations, calls, request, scores, run, _origins(parents, limits), relatives, doubtful, together, limits, stretches)
        for v in result["variants"]:
            if str(v["variant_id"]) in parents:
                v["parent_calls"] = parents[str(v["variant_id"])]
        result["family_genotypes"] = bool(parents)
        result["family_file_merged"] = merged_file
        result["family_results"] = family_state
        result["analysed_variants"] = analysed
        results.append(_with_in_house_counts(db, analysis_id, result))
    return results


def _with_in_house_counts(db: Session, analysis_id: UUID, result: dict) -> dict:
    """Add how many other cases of this laboratory carry each candidate (local frequency)."""
    from backend.app.domain.in_house_frequency import in_house_counts
    from backend.app.infrastructure.db.models import Analysis, Case

    analysis = db.get(Analysis, analysis_id)
    case = db.get(Case, analysis.case_id) if analysis is not None else None
    if case is None or not result.get("variants"):
        return result
    counts = in_house_counts(db, organization_id=case.organization_id, exclude_case_id=case.id,
                             variant_ids=[v["variant_id"] for v in result["variants"]])
    for v in result["variants"]:
        v["in_house_cases"] = counts["cases_with_variant"].get(str(v["variant_id"]), 0)
        v["in_house_cases_total"] = counts["cases_total"]
    result["basis"] = {**result.get("basis", {}), "in_house": "Other cases of this laboratory carrying the variant "
                       "(one count per case; the current case excluded)"}
    return result


def _relation(value: object) -> str:
    return str(value or "").strip().upper().removeprefix("BIOLOGICAL_")


def analysis_relative_calls(db: Session, analysis_id: UUID) -> dict[str, list[dict]]:
    """Every relative's recorded genotype per variant, with the relation, the sex and whether the relative is ill."""
    from backend.app.infrastructure.db.models import Analysis, PedigreeMember, SegregationObservation

    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return {}
    members = {m.id: {"member": str(m.id), "relation": _relation(m.relationship_to_proband), "sex": m.sex, "status": m.affected_status}
               for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == analysis.case_id)) if not m.is_proband}
    if not members:
        return {}
    calls: dict[str, list[dict]] = defaultdict(list)
    # Columns, not ORM objects: a trio exome has more than a hundred thousand of these.
    for variant_id, member_id, genotype, meta in db.execute(select(
        SegregationObservation.variant_id, SegregationObservation.pedigree_member_id,
        SegregationObservation.genotype, SegregationObservation.metadata_json,
    ).where(SegregationObservation.analysis_id == analysis_id,
            SegregationObservation.pedigree_member_id.in_(list(members)))):
        calls[str(variant_id)].append({**members[member_id], "genotype": genotype, "depth": (meta or {}).get("DP"), "quality": (meta or {}).get("GQ"),
                                       "allele_reads": (meta or {}).get("AD")})
    return dict(calls)


def _parents_of(relatives: dict[str, list[dict]]) -> dict[str, dict[str, dict]]:
    out = {}
    for variant_id, calls in relatives.items():
        parents = {c["relation"].lower(): {k: c.get(k) for k in ("genotype", "depth", "quality", "allele_reads")} for c in calls if c["relation"] in {"MOTHER", "FATHER"}}
        if parents:
            out[variant_id] = parents
    return out


def analysis_parent_calls(db: Session, analysis_id: UUID) -> dict[str, dict[str, dict]]:
    """Mother's and father's recorded genotype, depth and genotype quality, per variant."""
    return _parents_of(analysis_relative_calls(db, analysis_id))


def parentage_doubtful(db: Session, analysis_id: UUID) -> bool:
    """The newest family check found that the child does not fit the recorded parents."""
    from backend.app.domain.sample_identity_qc import TRIO_METRIC
    from backend.app.infrastructure.db.models import TechnicalQCObservation

    return db.scalar(select(TechnicalQCObservation.status).where(
        TechnicalQCObservation.analysis_id == analysis_id, TechnicalQCObservation.metric_name == TRIO_METRIC,
    ).order_by(TechnicalQCObservation.created_at.desc()).limit(1)) == "INCONSISTENT"


def _origins(calls: dict[str, dict[str, dict]], limits: ReadLimits = ReadLimits()) -> dict[str, str]:
    reads = lambda c: {"DP": c.get("depth"), "GQ": c.get("quality"), "AD": c.get("allele_reads")}  # noqa: E731
    return {vid: origin_with_reads(m.get("genotype"), f.get("genotype"), reads(m), reads(f), limits)
            for vid, c in calls.items() for m, f in [(c.get("mother") or {}, c.get("father") or {})]}


def analysis_parental_origins(db: Session, analysis_id: UUID) -> dict[str, str]:
    """Parental origin per variant from recorded segregation genotypes of the proband's mother and father."""
    from backend.app.domain.read_support import laboratory_read_limits

    return _origins(analysis_parent_calls(db, analysis_id), laboratory_read_limits(db, analysis_id))
