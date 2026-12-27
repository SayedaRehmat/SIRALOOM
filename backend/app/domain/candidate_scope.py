"""Which variants of a case enter evidence collection and ACMG classification.

Laboratories annotate every called variant (consequence, population frequency) but collect
evidence for and classify only clinical candidates: variants that can affect a protein or
splicing and are not common in the population. An exome has ~50-100k variants and a genome
~5 million; classifying every intergenic or common variant is not what laboratories do (it is
reported as "not prioritized"), and at genome scale it is not feasible.

The scope is laboratory policy: the analysis configuration if it sets one, otherwise the
laboratory's active CANDIDATE_SCOPE policy, otherwise the defaults. It is recorded in step metadata:

    "candidate_scope": {"mode": "CLINICAL_CANDIDATES" | "ALL_VARIANTS",
                        "max_population_frequency": 0.05}
    ("CLINICAL_CANDIDATES_AND_UTR" adds the untranslated ends of the genes)

Defaults: CLINICAL_CANDIDATES; maximum population frequency 5% (the ACMG/AMP 2015 BA1 level:
a variant above it is benign stand-alone and needs no evidence collection). Variants with no
population observation stay in scope (absence is not evidence of being common).

A variant that the laboratory's ClinVar release lists as pathogenic or likely pathogenic, with assertion
criteria and without conflict, is always a candidate, however common it is and wherever it lies: HFE
p.Cys282Tyr is carried by more than 5% of some populations, and CFTR c.3718-2477C>T lies deep in an intron.
A gene panel still limits the test to its genes.

A splicing prediction of 0.2 or more (ClinGen's limit for PP3) makes any variant a candidate, also a synonymous or deep
intronic one. So does a change that is harmless alone and changes the protein with its neighbor in the same codon, and
one that destroys another coding transcript than the main one.

A position without a called genotype (./.) is not a candidate, unless ClinVar knows the variant as disease-causing: the
caller looked there and did not find the variant. It stays in the list of all variants.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from uuid import UUID

DEFAULT_MAX_POPULATION_FREQUENCY = 0.05
# Also the untranslated ends of the genes (5' and 3' UTR). Of 118 such variants that experts call disease-causing, the
# default finds only those in ClinVar or with a splicing prediction; a laboratory that wants to look for new ones sets this.
UTR_MODE = "CLINICAL_CANDIDATES_AND_UTR"
UTR_TERMS = frozenset({"5_prime_utr_variant", "3_prime_utr_variant"})
# VEP terms that affect a protein or the splice machinery (HIGH/MODERATE impact, plus the
# splice-region terms VEP rates LOW but that labs review for splicing).
SPLICE_REGION_TERMS = frozenset({
    "splice_region_variant", "splice_donor_5th_base_variant", "splice_donor_region_variant",
    "splice_polypyrimidine_tract_variant",
})


SPLICE_SCORE = "splice_score"
SAME_CODON_CHANGE = "same_codon_change"
OTHER_TRANSCRIPT = "other_transcript"
RNA_PROMOTER = "rna_promoter"
RNA_PROMOTER_DISTANCE = 30   # RMRP: insertions between the TATA box and the start of the RNA stop its transcription
OTHER_REASONS = (SPLICE_SCORE, SAME_CODON_CHANGE, OTHER_TRANSCRIPT, RNA_PROMOTER)


def predicted_splicing(normalized: dict) -> float | None:
    """The splicing score when it reaches ClinGen's PP3 limit (Walker et al. 2023)."""
    from backend.app.acmg.evaluators import SPLICEAI_PP3_MIN

    splice = normalized.get("splice")
    score = splice.get("spliceai") if isinstance(splice, dict) else None
    return float(score) if isinstance(score, (int, float)) and score >= SPLICEAI_PP3_MIN else None


@dataclass(frozen=True)
class CandidateScope:
    mode: str
    max_population_frequency: float
    variant_ids: frozenset[UUID] | None  # None: every variant is in scope
    total: int
    in_scope: int
    excluded_common: int
    excluded_consequence: int
    excluded_outside_panel: int = 0
    panel_gene_count: int = 0
    excluded_no_call: int = 0   # the caller lists the position and says that it found no genotype there

    def includes(self, variant_id: UUID) -> bool:
        return self.variant_ids is None or variant_id in self.variant_ids

    def metadata(self) -> dict:
        return {"mode": self.mode, "max_population_frequency": self.max_population_frequency,
                "total_variants": self.total, "in_scope": self.in_scope,
                "excluded_common": self.excluded_common,
                "excluded_non_coding_non_splice": self.excluded_consequence,
                "excluded_outside_panel": self.excluded_outside_panel,
                "panel_gene_count": self.panel_gene_count, "excluded_no_call": self.excluded_no_call}


def scope_policy(configuration: dict | None) -> tuple[str, float]:
    raw = (configuration or {}).get("candidate_scope") or {}
    mode = str(raw.get("mode") or "CLINICAL_CANDIDATES").upper()
    if mode not in {"CLINICAL_CANDIDATES", UTR_MODE, "ALL_VARIANTS"}:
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


# Genes whose product is the RNA itself and whose variants cause Mendelian disease (OMIM): a change inside the RNA is
# "non_coding_transcript_exon_variant" for VEP and would otherwise never be interpreted (e.g. RNU4-2, ReNU syndrome).
DISEASE_RNA_GENES = frozenset({
    "RNU4-2", "RNU2-2", "RNU2-2P", "RNU5B-1", "RNU4ATAC", "RNU12", "RNU7-1", "RMRP", "TERC", "SNORD118", "MIR96", "MIR184", "MIR140",
    "MIR204", "RNU6-1", "RNU6-2", "RNU6-8", "RNU6-9",  # retinal disease
})


def in_disease_rna(effect: str, genes) -> bool:
    return "non_coding_transcript_exon_variant" in str(effect or "").lower() and any(
        str(g).upper() in DISEASE_RNA_GENES for g in genes or ())


def is_utr(effect: object) -> bool:
    return bool(UTR_TERMS & {t.strip().lower() for t in str(effect or "").replace("&", ",").split(",")})


def _consequence_qualifies(effect: str, genes=()) -> bool:
    from backend.app.application.triage import IMPACT_ORDER, consequence_impact

    if in_disease_rna(effect, genes):
        return True

    terms = {t.strip().lower() for t in str(effect or "").replace("&", ",").split(",") if t.strip()}
    if not terms:
        return True  # consequence unknown: cannot be ruled out
    if terms & SPLICE_REGION_TERMS:
        return True
    return IMPACT_ORDER[consequence_impact(effect)] >= IMPACT_ORDER["MODERATE"]


# Above this the selection is not a short list any more and is computed when needed.
MAX_KEPT_VARIANTS = 200_000
FREQUENCY_ORDER = {"FAF95_MAX": 0, "GRPMAX": 1, "GLOBAL": 2}


def scope_frequencies(rows) -> dict[UUID, float]:
    """Frequency used for scope per variant: FAF95 maximum, else group maximum, else global.

    rows: (variant_id, population_code, availability, allele_frequency).
    """
    frequency: dict[UUID, float] = {}
    best: dict[UUID, int] = {}
    for vid, code, availability, af in rows:
        if code not in FREQUENCY_ORDER or availability != "AVAILABLE" or af is None:
            continue
        if vid not in best or FREQUENCY_ORDER[code] < best[vid]:
            best[vid], frequency[vid] = FREQUENCY_ORDER[code], float(af)
    return frequency


def scope_reason(mode: str, threshold: float, effect: str, af: float | None,
                 genes: set[str] | None = None, panel_genes: set[str] | None = None,
                 known_disease: bool = False, other_reason: bool = False) -> str | None:
    """None when the variant is in scope, otherwise why it is not.

    With a gene panel selected for the case (a virtual panel on exome or genome data), only
    variants in the panel's genes are interpreted; the report states the panel as the test scope.
    other_reason: a splicing prediction, or a change together with its neighbor.
    """
    outside_panel = panel_genes is not None and not ({g.upper() for g in (genes or set())} & panel_genes)
    if mode == "ALL_VARIANTS" or known_disease:
        # A panel restricts the scope whatever the consequence/frequency mode.
        return "OUTSIDE_PANEL" if outside_panel else None
    if mode == UTR_MODE and is_utr(effect):
        other_reason = True
    if not other_reason and not _consequence_qualifies(str(effect or ""), genes):
        return "NON_CODING_NON_SPLICE"
    if af is not None and af > threshold:
        return "COMMON"
    if outside_panel:
        return "OUTSIDE_PANEL"
    return None


def variant_genes(normalized: dict) -> set[str]:
    """The gene the annotation selected for the variant (the gene ACMG and evidence use).

    Normalized annotations carry it as {"symbol": ...} (VEP/GeneBe normalizers) or a string.
    An overlapping gene the variant changes as well counts for the panel (``overlapping_genes``): triage then shows the
    panel's gene and says so.
    """
    genes: set[str] = set()
    gene = normalized.get("gene")
    if isinstance(gene, dict):
        genes.add(str(gene.get("symbol") or ""))
    elif gene:
        genes.add(str(gene))
    if not any(g.strip() for g in genes):
        for key in ("gene_symbol", "symbol"):
            if normalized.get(key):
                genes.add(str(normalized[key]))
    genes.update(str(g) for g in normalized.get("overlapping_genes") or [])
    return {g.strip().upper() for g in genes if g and g.strip()}


def scope_facts(normalized: dict) -> dict:
    """The few fields of a normalized annotation that decide whether a variant is a candidate.

    Stored beside each annotation. Reading them instead of the full annotation matters because the scope is
    computed again at review, sign-out and report: on a genome that meant decoding five million annotations
    inside a web request.
    """
    facts = {key: normalized[key] for key in ("effect", "consequence", "most_severe_consequence", "gene_symbol", "symbol")
             if normalized.get(key)}
    gene = normalized.get("gene")
    if gene:
        facts["gene"] = {"symbol": gene.get("symbol")} if isinstance(gene, dict) else gene
    if normalized.get("annotation_quarantine"):
        facts["annotation_quarantine"] = True
    overlapping = _damaged_overlapping_genes(normalized)
    if overlapping:
        facts["overlapping_genes"] = overlapping
    splicing = predicted_splicing(normalized)
    if splicing is not None:
        facts[SPLICE_SCORE] = splicing
    if not can_be_candidate(facts):
        promoter = disease_rna_promoter(normalized)
        if promoter:
            facts[RNA_PROMOTER] = promoter
        damage = other_transcript_damage(normalized)
        if damage:
            facts[OTHER_TRANSCRIPT] = damage
    return facts


def _damaged_overlapping_genes(normalized: dict) -> list[str]:
    """Other genes at the position whose preferred transcript the variant changes too: a panel may name one of them."""
    from backend.app.domain.consequence_severity import severity

    selected = variant_genes(normalized)
    return sorted({
        symbol for item in normalized.get("hgvs_consequences") or [] if isinstance(item, dict)
        and (item.get("mane_select") or item.get("canonical"))
        and (symbol := str(item.get("gene_symbol") or item.get("symbol") or "").strip().upper()) and symbol not in selected
        and severity(item.get("consequence_terms"), symbol)[0] >= 2
    })


def why_candidate(facts: dict, name: str) -> str:
    """The reason a reviewer reads, in triage and on the review page, for a variant whose own consequence looks harmless."""
    value = facts[name]
    if name == SPLICE_SCORE:
        return f"Predicted to change splicing (score {float(value):.2f}): check RNA"
    if name == RNA_PROMOTER:
        return f"Directly before the RNA gene {value}, where changes stop its transcription"
    return (f"Harmless on the main transcript, but damages another one ({value}): "
            "check whether that transcript matters for the disease")


def disease_rna_promoter(normalized: dict) -> str | None:
    """The RNA gene that causes disease and starts within a few bases of the variant."""
    for item in normalized.get("hgvs_consequences") or []:
        if isinstance(item, dict) and "upstream_gene_variant" in (item.get("consequence_terms") or []):
            symbol = str(item.get("gene_symbol") or item.get("symbol") or "").upper()
            if symbol in DISEASE_RNA_GENES and 0 < int(item.get("distance") or 0) <= RNA_PROMOTER_DISTANCE:
                return symbol
    return None


def other_transcript_damage(normalized: dict) -> str | None:
    """A stop, frameshift or splice-site change on a coding transcript other than the one shown.

    The variant is judged on the gene's main transcript, where it can be a harmless intron change while it destroys an
    exon that another transcript uses (PAX2 NC_000010.11:g.100787013T>C, pathogenic in ClinVar, two stars).
    """
    from backend.app.application.triage import IMPACT_ORDER
    from backend.app.domain.consequence_severity import severity

    for item in normalized.get("hgvs_consequences") or []:
        terms = [str(t).lower() for t in item.get("consequence_terms") or []] if isinstance(item, dict) else []
        if any(t.startswith(("nmd_transcript", "non_coding_transcript")) for t in terms):
            continue
        if terms and severity(terms)[0] >= IMPACT_ORDER["HIGH"]:
            return f"{item.get('transcript_id')}: {terms[0].replace('_', ' ')}"
    return None


KNOWN_DISEASE = "clinvar_known_disease"


def mark_known_disease_variants(db, analysis, canonical_keys) -> int:
    """Record on this analysis' annotations which variants ClinVar lists as disease-causing.

    canonical_keys: every such variant of the release used by the analysis. Written once, before the
    candidates are chosen, so review, sign-out and report later see the same candidates.
    """
    from sqlalchemy import select

    from backend.app.infrastructure.db.bulk import chunks
    from backend.app.infrastructure.db.models import Annotation, Variant

    marked = 0
    for batch in chunks(canonical_keys, 5_000):
        for row in db.scalars(select(Annotation).join(Variant, Variant.id == Annotation.variant_id).where(
                Annotation.analysis_id == analysis.id, Variant.canonical_key.in_(batch))):
            facts = row.scope_facts if isinstance(row.scope_facts, dict) else scope_facts((row.payload or {}).get("normalized") or {})
            if not facts.get(KNOWN_DISEASE):
                row.scope_facts = {**facts, KNOWN_DISEASE: True}
            marked += 1
    db.commit()
    return marked


def can_be_candidate(facts: dict | str | None) -> bool:
    """Whether the consequence alone leaves the variant a possible candidate (frequency and panel come later)."""
    import json

    facts = json.loads(facts) if isinstance(facts, str) else facts or {}
    if facts.get("annotation_quarantine"):
        return False
    if any(facts.get(name) for name in OTHER_REASONS):
        return True
    return _consequence_qualifies(str(
        facts.get("effect") or facts.get("consequence") or facts.get("most_severe_consequence") or ""), variant_genes(facts))


def case_scope_panel_genes(db, analysis) -> set[str] | None:
    """Green genes of the panels fixed for the analysis when it was created; None without a panel.

    A panel without green genes yields an empty set, which excludes every variant.
    """
    snapshot = (analysis.configuration or {}).get("interpretation_panel")
    if not isinstance(snapshot, dict) or not snapshot.get("restricted", True):
        return None
    return {str(g).upper() for g in snapshot.get("gene_names") or snapshot.get("genes") or []}


def _scope_key(mode: str, threshold: float, panel: set[str] | None) -> dict:
    return {"mode": mode, "threshold": threshold, "panel": None if panel is None else sorted(panel)}


def compute_candidate_scope(db, analysis, *, refresh: bool = False) -> CandidateScope:
    """The variants interpreted in this analysis.

    The workflow computes it when annotation and frequencies are complete (``refresh``) and keeps it on the
    analysis. Later readers (review, sign-out, report) use the settings the analysis was run with: a later change
    of the laboratory's policy is for new analyses. Before, it reopened finished cases with variants for which no
    evidence had been collected. Another gene panel of the case is still applied at once.
    """
    from backend.app.platform.workflows import is_chromosomes, is_cnv, is_gene_copies, is_mito, is_pgx, is_rearrangements, is_repeats

    if is_cnv(analysis):
        from backend.app.cnv.scope import cnv_scope

        return cnv_scope(db, analysis)
    if is_gene_copies(analysis) or is_repeats(analysis) or is_rearrangements(analysis) or is_chromosomes(analysis) or is_pgx(analysis):   # only what a person must decide on was stored
        from sqlalchemy import select

        from backend.app.infrastructure.db.models import Annotation

        ids = frozenset(db.scalars(select(Annotation.variant_id).where(Annotation.analysis_id == analysis.id)))
        return CandidateScope("GENE_COPIES" if is_gene_copies(analysis) else "CHROMOSOMES" if is_chromosomes(analysis) else "PHARMACOGENOMICS" if is_pgx(analysis) else "REPEATS" if is_repeats(analysis) else "REARRANGEMENTS", 1.0, ids, len(ids), len(ids), 0, 0)
    if is_mito(analysis):
        from backend.app.mito.scope import mito_scope

        return mito_scope(db, analysis)
    kept = getattr(analysis, "candidate_scope", None)
    kept = kept if isinstance(kept, dict) and not refresh else {}
    used = kept.get("key") or {}
    if used and not (analysis.configuration or {}).get("candidate_scope"):
        mode, threshold = used["mode"], used["threshold"]
    else:
        mode, threshold = scope_policy(effective_scope_configuration(db, analysis))
    panel = case_scope_panel_genes(db, analysis)
    key = _scope_key(mode, threshold, panel)
    if not refresh:
        if kept.get("key") == key and "variant_ids" in kept:
            ids = kept["variant_ids"]
            return CandidateScope(mode, threshold, None if ids is None else frozenset(UUID(i) for i in ids), *kept["counts"])
    scope = _select_candidates(db, analysis, mode, threshold, panel)
    if refresh:
        analysis.candidate_scope = {
            "key": key,
            "variant_ids": None if scope.variant_ids is None else sorted(str(i) for i in scope.variant_ids),
            "counts": [getattr(scope, f.name) for f in fields(scope)][3:],
        } if scope.variant_ids is None or len(scope.variant_ids) <= MAX_KEPT_VARIANTS else {
            "key": key,  # too many to keep: only the settings
        }
        db.commit()
    return scope


def _select_candidates(db, analysis, mode, threshold, panel) -> CandidateScope:
    """Stream the analysis' annotations and population data; never loads every payload at once."""
    from sqlalchemy import case, select

    from backend.app.infrastructure.db.bulk import chunks
    from backend.app.infrastructure.db.models import Annotation, PopulationObservation
    from backend.app.infrastructure.db.probe import variant_rows

    seen: set[UUID] = set()
    in_scope: set[UUID] = set()
    _quarantined: set[UUID] = set()
    waiting: dict[UUID, str | None] = {}
    common = consequence = outside_panel = no_call = 0
    stream = db.execute(
        # The full annotation is opened only for rows written before scope_facts existed.
        select(
            Annotation.variant_id, Annotation.scope_facts,
            case((Annotation.scope_facts.is_(None), Annotation.payload["normalized"]), else_=None),
            Annotation.sample_call["zygosity"].as_string(),
        ).where(Annotation.analysis_id == analysis.id)
        # The first annotation of each variant decides (the one the variant table displays). Read in the order in which
        # they were stored: by variant id, a random number, nearly every row of a genome was its own jump on the disk.
        .order_by(Annotation.created_at, Annotation.id)
        .execution_options(yield_per=2000)
    )
    for vid, facts, normalized, zygosity in stream:
        if vid in seen:
            continue
        seen.add(vid)
        normalized = facts if isinstance(facts, dict) else normalized if isinstance(normalized, dict) else {}
        if normalized.get("annotation_quarantine"):
            # Declined by the annotation tool (bounded quarantine): listed and disclosed, never a candidate.
            consequence += 1
            _quarantined.add(vid)
            continue
        if mode == "ALL_VARIANTS" and panel is None:
            continue
        effect = normalized.get("effect") or normalized.get("consequence") or normalized.get("most_severe_consequence") or ""
        known = bool(normalized.get(KNOWN_DISEASE))
        if zygosity == "NO_CALL" and not known and mode != "ALL_VARIANTS":
            # DeepVariant writes each place it looked at and rejected (RefCall, ./.): half of its candidates in an exome.
            no_call += 1
            continue
        reason = scope_reason(mode, threshold, str(effect), None, variant_genes(normalized), panel, known,
                              any(normalized.get(name) for name in OTHER_REASONS))
        if reason != "NON_CODING_NON_SPLICE" and mode != "ALL_VARIANTS" and not known:
            waiting[vid] = reason   # its frequency is asked below: a few thousand of a genome's millions
            continue
        if reason == "NON_CODING_NON_SPLICE":
            consequence += 1
            continue
        if reason == "OUTSIDE_PANEL":
            outside_panel += 1
            continue
        in_scope.add(vid)
    for batch in chunks(list(waiting), 5_000):
        frequency = scope_frequencies(variant_rows(
            db, PopulationObservation, analysis.id, batch,
            (PopulationObservation.variant_id, PopulationObservation.population_code,
             PopulationObservation.availability, PopulationObservation.allele_frequency),
            PopulationObservation.population_code.in_(list(FREQUENCY_ORDER)),
            PopulationObservation.availability == "AVAILABLE"))
        for vid in batch:
            af = frequency.get(vid)
            if af is not None and af > threshold:
                common += 1
            elif waiting[vid] == "OUTSIDE_PANEL":
                outside_panel += 1
            else:
                in_scope.add(vid)
    if mode == "ALL_VARIANTS" and panel is None:
        if consequence:
            in_all = frozenset(seen) - frozenset(_quarantined)
            return CandidateScope(mode, threshold, in_all, len(seen), len(in_all), 0, consequence)
        return CandidateScope(mode, threshold, None, len(seen), len(seen), 0, 0)
    return CandidateScope(mode, threshold, frozenset(in_scope), len(seen), len(in_scope), common, consequence,
                          outside_panel, len(panel or ()), no_call)
