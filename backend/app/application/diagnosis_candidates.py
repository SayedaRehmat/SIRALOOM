"""Most-likely-diagnosis list: genes ranked for curation, each with the reasons in plain words.

This orders the reviewer's work; it is not a diagnosis. Every point of the score is shown, so the reviewer
sees why a gene is high and can disagree:

* variant evidence – best automated classification in the gene (Pathogenic 4, Likely pathogenic 3, VUS 1)
  and the triage tier (Tier 1 = 3, Tier 2 = 2, Tier 3 = 1);
* known variant – +1 when ClinVar lists a variant of the gene as (likely) pathogenic and the patient's genotype fits the
  gene's way of inheritance: a carrier of one recessive variant gets no point;
* phenotype – how far Exomiser's phenotype score lies above 0.5, from 0 to 4 points. Exomiser gives 0.5 to a gene that has no
  match of its own and only interacts with a gene that has one: 60% of all scored genes of an exome. Counting it gave
  2 points to each of them and pushed genes without any phenotype data (new disease genes) far down;
* inheritance – the genotypes fit at least one mode of inheritance (+1), and +1 more when that is the mode
  Exomiser associates with the gene's disease;
* family – a de novo candidate, a compound heterozygote confirmed in trans, or an ill relative with the same genotype (+1);
  a healthy relative with the genotype that should cause the disease, or an ill relative without it (-2). Neither de novo
  nor trans counts while the family check says that the recorded parents do not fit the child.

Genes with the same score are ordered by Exomiser's combined score (phenotype and variant together).
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from backend.app.reporting.variant_report import is_known_pathogenic

MODELS = ("AUTOSOMAL_DOMINANT", "AUTOSOMAL_RECESSIVE", "X_LINKED")
CLASS_POINTS = {"PATHOGENIC": 4, "LIKELY_PATHOGENIC": 3, "UNCERTAIN_SIGNIFICANCE": 1, "VUS": 1}
TIER_POINTS = {"TIER_1": 3, "TIER_2": 2, "TIER_3": 1}
NO_OWN_MATCH = 0.5   # Exomiser phenotype score
MOI_CODES = {"AD": "AUTOSOMAL_DOMINANT", "AR": "AUTOSOMAL_RECESSIVE", "XD": "X_LINKED", "XR": "X_LINKED", "XL": "X_LINKED"}
MODEL_WORDS = {"AUTOSOMAL_DOMINANT": "autosomal dominant", "AUTOSOMAL_RECESSIVE": "autosomal recessive", "X_LINKED": "X-linked"}


def _norm_class(value: Any) -> str:
    return str(value or "").strip().upper().replace(" ", "_").replace("-", "_")


def rank_candidates(triage_by_model: dict[str, dict], *, limit: int = 20) -> list[dict[str, Any]]:
    genes: dict[str, dict[str, Any]] = defaultdict(lambda: {"variants": {}, "models": set()})
    for model, result in triage_by_model.items():
        for v in result.get("variants") or []:
            gene = str(v.get("gene") or "").upper()
            if not gene:
                continue
            entry = genes[gene]
            entry["models"].add(model)
            trusted = not result.get("parentage_doubtful")
            proven = trusted and (v.get("parental_origin") == "DE_NOVO_CANDIDATE" or v.get("compound_heterozygous_phase") == "IN_TRANS")
            value = -2 if v.get("family_fit") == "CONTRADICTS" else 1 if proven or v.get("family_fit") == "SUPPORTS" else 0
            # The best explanation of the family counts: the strongest variant first, then the way of inheritance that fits best.
            place = {"TIER_1": 0, "TIER_2": 1, "TIER_3": 2}.get(v.get("tier"), 3)
            if (-place, value) > entry.get("family", (-9, -9))[:2]:
                entry["family"] = (-place, value, list(v.get("tier_reasons") or []) if v.get("family_fit") else [], trusted)
            known = entry["variants"].setdefault(str(v["variant_id"]), v)
            # Phase is worked out by the recessive triage only; the dominant row of the same variant lacks it.
            if v.get("compound_heterozygous_phase") and not known.get("compound_heterozygous_phase"):
                entry["variants"][str(v["variant_id"])] = {**known, "compound_heterozygous_phase": v["compound_heterozygous_phase"]}
            if is_known_pathogenic(v.get("clinvar_significance")):
                moi = MOI_CODES.get(str(v.get("exomiser_moi") or "").upper())
                if moi is None or moi == model:
                    entry["known"] = True
    out = []
    for gene, entry in genes.items():
        variants = list(entry["variants"].values())
        best_class = max((_norm_class(v.get("classification")) for v in variants), key=lambda c: CLASS_POINTS.get(c, 0))
        best_tier = min((v.get("tier") for v in variants), key=lambda t: {"TIER_1": 0, "TIER_2": 1, "TIER_3": 2}.get(t, 3))
        pheno = next((v for v in variants if v.get("phenotype_score") is not None), None)
        exomiser_moi = MOI_CODES.get(str((pheno or {}).get("exomiser_moi") or "").upper())
        components = {
            "classification": CLASS_POINTS.get(best_class, 0),
            "tier": TIER_POINTS.get(best_tier, 0),
            "known": 1 if entry.get("known") else 0,
            "phenotype": round(max(0.0, float(pheno["phenotype_score"]) - NO_OWN_MATCH) * 8, 2) if pheno else 0.0,
            "inheritance": (1 if entry["models"] else 0) + (1 if exomiser_moi and exomiser_moi in entry["models"] else 0),
            "family": entry["family"][1],
        }
        reasons = []
        if components["classification"]:
            reasons.append(f"Best classification in {gene}: {best_class.replace('_', ' ').lower()}.")
        if best_tier in TIER_POINTS:
            tier_reason = next((v.get("tier_reasons") or [""] for v in variants if v.get("tier") == best_tier), [""])[0]
            reasons.append(f"{best_tier.replace('_', ' ').title()}: {tier_reason}".rstrip(": "))
        if components["known"]:
            reasons.append("ClinVar lists a variant of this gene in the patient as pathogenic or likely pathogenic.")
        if pheno and components["phenotype"] < 0.1:
            reasons.append(f"No phenotype match of its own (Exomiser phenotype score {float(pheno['phenotype_score']):.2f}).")
        elif pheno:
            reasons.append(f"Phenotype match: Exomiser phenotype score {float(pheno['phenotype_score']):.2f}"
                           + (f", rank {pheno['phenotype_rank']}" if pheno.get("phenotype_rank") else "") + ".")
        else:
            reasons.append("No phenotype match available (no prioritization run, or the gene was not ranked).")
        reasons.append("Genotypes fit " + " and ".join(MODEL_WORDS[m] for m in MODELS if m in entry["models"]) + " inheritance."
                       + (f" Exomiser links the gene's disease to {MODEL_WORDS[exomiser_moi]} inheritance." if exomiser_moi else ""))
        trusted = entry["family"][3]
        reasons.extend(r for r in entry["family"][2] if r.startswith(("The healthy", "The ill")))
        place = lambda v: f"{v.get('chromosome')}:{v.get('position')}"  # noqa: E731
        known_by_parent = {side: [place(v) for v in variants if v.get("parental_origin") == side and v.get("zygosity") in {"HETEROZYGOUS", "HET"}
                                  and is_known_pathogenic(v.get("clinvar_significance"))] for side in ("MATERNAL", "PATERNAL")}
        for side, places in known_by_parent.items():
            if len(places) > 1 and trusted:
                reasons.append(f"Known disease variants on the same copy of the gene, all from the {'mother' if side == 'MATERNAL' else 'father'}: "
                               f"{' and '.join(places)}. The other copy does not carry them.")
        for v in variants:
            if v.get("parental_origin") == "NOT_SEEN_PARENT_UNCLEAR":
                reasons.append("Not seen in the parents, but a parent was not read well here: whether it is new in the child is open.")
            if v.get("parental_origin") == "DE_NOVO_CANDIDATE":
                reasons.append("De novo candidate (absent from both tested parents)." if trusted
                               else "Not seen in the recorded parents, but the family check says that they do not fit the child.")
            if v.get("compound_heterozygous_phase") == "IN_TRANS" and trusted:
                reasons.append("Compound heterozygote confirmed in trans from parental genotypes: " + " and ".join(
                    " or ".join(place(x) for x in variants if x.get("compound_heterozygous_phase") == "IN_TRANS" and x.get("parental_origin") == side) + f" ({word})"
                    for side, word in (("MATERNAL", "mother"), ("PATERNAL", "father"))) + ".")
        out.append({
            "gene": gene, "score": round(sum(components.values()), 2), "components": components,
            "best_classification": best_class or None, "best_tier": best_tier,
            "fitting_models": [m for m in MODELS if m in entry["models"]],
            "variants": [{k: v.get(k) for k in ("variant_id", "chromosome", "position", "reference", "alternate", "consequence",
                                                "protein_change", "zygosity", "classification", "tier", "parental_origin", "read_support", "check_first")}
                         for v in variants],
            "exomiser_combined_score": max((float(v.get("exomiser_combined_score") or 0) for v in variants), default=0.0),
            "reasons": list(dict.fromkeys(reasons)),
        })
    out.sort(key=lambda c: (-c["score"], -c["exomiser_combined_score"], c["gene"]))
    for rank, candidate in enumerate(out, start=1):
        candidate["rank"] = rank
    return out[:limit]


def diagnosis_candidates(db, analysis_id, *, panel_genes: frozenset[str] = frozenset(), limit: int = 20) -> dict[str, Any]:
    from backend.app.application.triage import TriageRequest, triage_requests

    by_model = dict(zip(MODELS, triage_requests(db, analysis_id, [
        TriageRequest(inheritance_model=model, panel_genes=panel_genes) for model in MODELS]), strict=True))
    return {"basis": __doc__.strip().split("\n\n", 1)[1], "candidates": rank_candidates(by_model, limit=limit),
            "phenotype_prioritisation": next(iter(by_model.values())).get("phenotype_prioritisation")}
