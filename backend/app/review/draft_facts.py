"""The facts of a variant for a first draft of the text on the report (lib/draft-text.ts writes the sentences).

Only what is stored with the case, nothing concluded: the geneticist writes the conclusion, corrects the draft and signs.
"""
from __future__ import annotations

from typing import Any


def draft_facts(*, shown: dict[str, Any], call: dict | None, population, scores: dict[str, Any], clinvar: dict | None, relations: dict[str, str | None],
                trio_status: str | None, evidence, criteria: list[dict], result: str | None, findings: list[tuple[str, tuple[str, ...], int]],
                reads: dict[str, dict] | None = None, limits=None) -> dict[str, Any]:
    """``shown``: display fields; ``relations``: genotype of MOTHER and FATHER; ``criteria``: those that count now."""
    from backend.app.application.triage import origin_with_reads
    from backend.app.domain.consequence_severity import SEVERITY_ORDER
    from backend.app.domain.read_support import ReadLimits
    from backend.app.domain.release_changes import ESTABLISHED, frequency

    terms = {t.strip() for t in str(shown.get("consequence") or "").replace("&", ",").split(",") if t.strip()}
    main = [p for p in population if p.population_level != "SECONDARY"]
    value = frequency(main)
    origin = origin_with_reads(relations.get("MOTHER"), relations.get("FATHER"), (reads or {}).get("MOTHER"), (reads or {}).get("FATHER"),
                               limits or ReadLimits()) if relations else None
    diseases = {}
    for e in evidence:
        payload = e.payload if isinstance(e.payload, dict) else {}
        if e.evidence_type == "GENE_DISEASE" and str(payload.get("classification") or "").upper() in ESTABLISHED and payload.get("disease"):
            diseases.setdefault(str(payload["disease"]), str(payload["classification"]))
    best = max(findings, key=lambda f: len(f[1]), default=None)
    dosage, zygosity = (call or {}).get("selected_alt_dosage"), str((call or {}).get("zygosity") or "").upper()
    one_chromosome = zygosity.startswith(("HEMI", "HAPLOID"))
    tail = lambda text: str(text or "").rsplit(":", 1)[-1] or None  # noqa: E731
    return {
        "gene": shown.get("gene"), "coding_change": tail(shown.get("coding_change")), "protein_change": tail(shown.get("protein_change")),
        # On the only X of a man the caller writes one or two copies for the same thing: no number is written then.
        "copies": dosage if dosage in {1, 2} and not one_chromosome else None,
        "unclear": dosage == 0,        # the caller gave the patient no genotype here, for example ./.
        "effect": next((t for t in SEVERITY_ORDER if t in terms), None),
        "frequency": value, "frequency_of_all": value is not None and not any(p.population_level == "GROUP_MAXIMUM" and p.availability == "AVAILABLE" for p in main),
        # What gnomAD says about the place: NOT_FOUND, SOURCE_QC_FAILED (listed, but gnomAD itself warns) or NOT_COVERED (not read well).
        "population_status": next((str(p.availability) for p in main if p.population_level == "GLOBAL"), None),
        # Listed as absent at a place that was read, or not listed without knowing how well it was read.
        "absent_where_read": value == 0,
        "clinvar": {"class": clinvar["class"], "review_status": clinvar["review_status"]} if clinvar else None,
        "origin": origin, "parents_confirmed": trio_status == "CONSISTENT",
        "scores": {name: scores[key] for key, name in (("revel", "REVEL"), ("alphamissense", "AlphaMissense"), ("spliceai", "SpliceAI")) if isinstance(scores.get(key), (int, float))},
        "diseases": [{"name": n, "class": c} for n, c in list(diseases.items())[:2]],
        "findings": {"disease": best[0], "fits": list(best[1]), "total": best[2]} if best else None,
        "criteria": [{"criterion": c["criterion"], "strength": c["strength"]} for c in criteria if c.get("strength")],
        "class": result,
    }
