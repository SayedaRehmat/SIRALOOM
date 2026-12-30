"""Which mitochondrial calls a person must decide on, and what the report says about the others."""
from __future__ import annotations

from collections import Counter

from sqlalchemy import select


def mito_scope(db, analysis):
    from backend.app.domain.candidate_scope import CandidateScope
    from backend.app.infrastructure.db.models import Annotation
    from backend.app.mito.criteria import BENIGN_STRONG

    reasons = {variant_id: str((facts or {}).get("mito") or "CANDIDATE") for variant_id, facts in db.execute(
        select(Annotation.variant_id, Annotation.scope_facts).where(Annotation.analysis_id == analysis.id))}
    counts = Counter(reasons.values())
    chosen = frozenset(v for v, reason in reasons.items() if reason == "CANDIDATE")
    return CandidateScope("MITOCHONDRIAL", BENIGN_STRONG, chosen, len(reasons), len(chosen), counts["COMMON"], counts["NO_GENE"] + counts["SYNONYMOUS"])


def disclosure(db, analysis_id, left_out: dict, limit: float | None) -> str:
    from backend.app.infrastructure.db.models import Annotation
    from backend.app.mito.evaluate import percent

    counts = Counter(str((facts or {}).get("mito")) for facts in db.scalars(select(Annotation.scope_facts).where(Annotation.analysis_id == analysis_id)))
    text = ""
    if limit:
        text += f" Mitochondrial variants below a level of {percent(limit)} were assessed only when ClinVar lists them as disease-causing."
    for reason, words in (("COMMON", "that are common in the population"), ("NO_GENE", "outside the genes"), ("SYNONYMOUS", "that do not change the protein"),
                          ("LOW_LEVEL", "below this level"), ("FILTERED_BY_THE_CALLER", "that the caller marked as doubtful")):
        if counts[reason]:
            text += f" {counts[reason]} mitochondrial variant(s) {words} were not assessed further."
    unread = sum(int(left_out.get(k) or 0) for k in ("REFERENCE_MISMATCH", "OTHER_STRUCTURAL_VARIANT"))
    if unread:
        text += f" {unread} mitochondrial record(s) could not be read (large deletions, or another reference sequence) and were not assessed."
    return text
