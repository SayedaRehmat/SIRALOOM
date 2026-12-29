"""What the variant databases and the laboratory's earlier patients already say about criteria that a person decides.

Like suggestions.py: nothing here counts for the class until the reviewer accepts it. The limits below only decide when a
line is shown. They are SIRALOOM's own, not ClinGen's, and the text says so; a strength is given only where a published rule
names it (Richards et al. 2015 for PP2, BP1 and PM2; Abou Tayoun et al. 2018 for PVS1).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

NEAR = 8                 # positions of the protein on each side
PM1_VARIANTS = 4
GENE_VARIANTS = 10       # disease-causing variants before anything is said about a gene
SMALL_SHARE = 0.1
LOF_VARIANTS = 3
NULL = {"stop_gained", "frameshift_variant"}
SPLICE = {"splice_donor_variant", "splice_acceptor_variant"}
OWN_LIMITS = "The limits for this line are SIRALOOM's own, not ClinGen's."


@dataclass(frozen=True)
class GeneFacts:
    terms: frozenset[str] = frozenset()                       # consequence on the chosen transcript
    states: dict[str, str] = field(default_factory=dict)
    lof_established: bool = False                             # the rules or the laboratory's list say so
    mane_select: bool = False
    nmd_predicted: bool | None = None
    read_together: bool = False                               # another variant of the patient changes the effect of this one
    counts: dict[str, int] | None = None                      # ClinVar, whole gene; None when it was not looked up
    near: dict[str, int] | None = None                        # ClinVar missense at neighboring positions
    two_copies: int | None = None                             # people with two copies in the population data
    chromosome: str = ""
    absent_unproven: bool = False                             # not listed, and nothing says how well the position was read
    other_patients: int = 0
    shared: tuple[tuple[str, int], ...] = ()                  # finding of this patient, other patients who also have it


def _row(criterion: str, strength: str | None, reason: str, *check: str, evidence: str) -> dict:
    return {"criterion": criterion, "strength": strength, "reason": reason, "check": [c for c in check if c], "evidence_type": evidence}


def _pvs1(f: GeneFacts) -> dict | None:
    null, splice, start = f.terms & NULL, f.terms & SPLICE, "start_lost" in f.terms
    if f.states.get("PVS1") != "REQUIRES_REVIEW" or f.read_together or not (null or splice or start):
        return None
    if not f.lof_established:
        n = (f.counts or {}).get("truncating_pathogenic") or 0
        return None if n < LOF_VARIANTS else _row(
            "PVS1", None, f"ClinVar lists {n} disease-causing variants in this gene that stop the protein early.",
            "PVS1 needs a gene in which loss of function causes the disease. If this is so, add the gene under Workspace settings.",
            OWN_LIMITS, evidence="CLINVAR_GENE")
    if not f.mane_select:
        return None
    exon = "Not usable when healthy people often have such variants in this exon, or when important transcripts do not use it."
    lowest = "The strength is the lowest one of this path in ClinGen's PVS1 rules."
    if splice:
        return _row("PVS1", "MODERATE", "The variant destroys a splice site, in a gene in which loss of function causes the disease.", lowest,
                    "Very strong when the lost exon breaks the reading frame and the RNA is broken down. Strong when an important part or more than 10% of the protein is lost.",
                    exon, evidence="CONSEQUENCE")
    if null:
        return None if f.nmd_predicted is not False else _row(
            "PVS1", "MODERATE", "The protein stops early, but the RNA is probably not broken down.", lowest,
            "Strong when an important part or more than 10% of the protein is lost.", exon, evidence="CONSEQUENCE")
    return _row("PVS1", "SUPPORTING", "The variant destroys the start of the protein, in a gene in which loss of function causes the disease.", lowest,
                "Moderate when disease-causing variants are known before the next possible start.",
                "Not usable when another transcript starts elsewhere.", evidence="CONSEQUENCE")


def _missense(f: GeneFacts) -> list[dict | None]:
    if "missense_variant" not in f.terms:
        return []
    rows: list[dict | None] = []
    open_ = lambda c: f.states.get(c) == "REQUIRES_REVIEW"  # noqa: E731
    if f.near and open_("PM1") and f.near["pathogenic"] >= PM1_VARIANTS and not f.near["benign"]:
        rows.append(_row("PM1", None, f"ClinVar lists {f.near['pathogenic']} disease-causing and no harmless amino acid changes within {NEAR} positions of this one.",
                         "PM1 needs a hot spot or an important part of the protein. Look up what this part does.", OWN_LIMITS, evidence="CLINVAR_GENE"))
    if f.counts:
        bad, good, short = f.counts["missense_pathogenic"], f.counts["missense_benign"], f.counts["truncating_pathogenic"]
        if open_("PP2") and bad >= GENE_VARIANTS and good <= SMALL_SHARE * (bad + good):
            rows.append(_row("PP2", "SUPPORTING", f"Amino acid changes often cause disease in this gene: ClinVar lists {bad} disease-causing and {good} harmless ones.",
                             "Check in gnomAD that the gene has fewer amino acid changes than expected (missense Z score).", OWN_LIMITS, evidence="CLINVAR_GENE"))
        if open_("BP1") and short >= GENE_VARIANTS and bad <= SMALL_SHARE * (bad + short):
            rows.append(_row("BP1", "SUPPORTING", f"Mostly early stops cause disease in this gene: ClinVar lists {short} of them and {bad} disease-causing amino acid changes.",
                             "Not usable in a part of the protein where amino acid changes are known to cause disease.", OWN_LIMITS, evidence="CLINVAR_GENE"))
    return rows


def suggest_gene(f: GeneFacts) -> list[dict]:
    rows = [_pvs1(f), *_missense(f)]
    if f.absent_unproven and f.states.get("PM2") == "REQUIRES_REVIEW":
        rows.append(_row("PM2", "SUPPORTING", "gnomAD does not list this variant, but SIRALOOM cannot see how well gnomAD read this position.",
                         "Look up the position in gnomAD: many people must have been read there.",
                         "With gnomAD's allele number file (all sites), SIRALOOM decides this by itself. Ask your administrator.", evidence="POPULATION"))
    if f.two_copies and f.states.get("BS2") == "REQUIRES_REVIEW":
        rows.append(_row("BS2", None, f"People in gnomAD with two copies of this variant: {f.two_copies}.",
                         "This counts only when the disease always appears, and early in life.",
                         "On chromosome X, men with the variant are not in this number." if f.chromosome == "X" else "", evidence="POPULATION"))
    if f.shared and f.states.get("PS4") == "REQUIRES_REVIEW" and f.states.get("PM2") in {"PROPOSED", "ACCEPTED", "MODIFIED"}:
        words = ", ".join(f"{label} ({n})" for label, n in f.shared)
        rows.append(_row("PS4", None, f"Other patients of your laboratory with this variant: {f.other_patients}. Findings they share with this patient: {words}.",
                         "Count only patients who are not related, and each patient once.",
                         "The number needed is different for each gene and disease.", evidence="LABORATORY"))
    return [r for r in rows if r]


def gene_query(normalized: dict[str, Any], protein: dict[str, Any] | None) -> dict[str, Any] | None:
    """Which transcript, and for an amino acid change which position, to look up in ClinVar for these suggestions."""
    if protein is not None:
        return {"transcript": protein["transcript"], "position": protein["position"]}
    selection = normalized.get("transcript_selection") if isinstance(normalized.get("transcript_selection"), dict) else {}
    mane = str(normalized.get("mane_select") or "")
    terms = {t.strip() for t in str(normalized.get("effect") or "").replace("&", ",").split(",")}
    if terms & (NULL | SPLICE | {"start_lost"}) and mane.startswith("NM_") and str(selection.get("status") or "").startswith("SELECTED_MANE_SELECT"):
        return {"transcript": mane.split(".", 1)[0], "position": None}
    return None


def gene_facts(db, *, analysis, variant, normalized: dict[str, Any], assessments, evidence, population, present: dict[str, str]) -> GeneFacts:
    from backend.app.domain.lab_history import patients_with_same_findings

    by = {a.criterion: a for a in assessments}
    pvs1 = ((by["PVS1"].automated_assessment or {}).get("metadata") or {}) if "PVS1" in by else {}
    context = next((e.payload for e in evidence if (e.payload or {}).get("interpretive_use") == "CLINVAR_GENE"), None) or {}
    main = [p for p in population if p.population_level == "GLOBAL"]
    listed = [p for p in main if p.availability == "AVAILABLE"]
    states = {a.criterion: a.state for a in assessments}
    others, shared = (patients_with_same_findings(db, analysis, variant.id, present) if states.get("PS4") == "REQUIRES_REVIEW" else (0, ()))
    return GeneFacts(
        terms=frozenset(t.strip() for t in str(normalized.get("effect") or "").replace("&", ",").split(",") if t.strip()), states=states,
        lof_established=pvs1.get("lof_mechanism_established") is True, mane_select=pvs1.get("mane_select") is True,
        nmd_predicted=pvs1.get("nmd_predicted"), read_together=bool(pvs1.get("read_together")),
        counts=context.get("gene"), near=context.get("near"),
        two_copies=max((p.homozygote_count or 0 for p in listed), default=0), chromosome=str(variant.chromosome).removeprefix("chr").upper(),
        absent_unproven=bool(main) and not listed and any(p.availability == "NOT_FOUND" for p in main), other_patients=others, shared=shared)
