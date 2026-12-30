"""Which copy-number calls a person must decide on."""
from __future__ import annotations

from collections import Counter

from sqlalchemy import select


def in_panel(panel: set[str] | None, genes) -> bool:
    return panel is None or bool(panel & {str(g).upper() for g in genes})


def cnv_scope(db, analysis):
    """Calls that touch an exon or a curated region, are not common, and (with a gene panel) touch a gene of the panel."""
    from backend.app.domain.candidate_scope import CandidateScope, case_scope_panel_genes
    from backend.app.infrastructure.db.models import Annotation

    panel = case_scope_panel_genes(db, analysis)
    counts, chosen, total = Counter(), set(), 0
    for variant_id, facts in db.execute(select(Annotation.variant_id, Annotation.scope_facts).where(Annotation.analysis_id == analysis.id)):
        total += 1
        facts = facts or {}
        reason = str(facts.get("cnv") or "CANDIDATE")
        if reason == "CANDIDATE" and not in_panel(panel, facts.get("genes") or []):
            reason = "OUTSIDE_PANEL"
        counts[reason] += 1
        if reason == "CANDIDATE":
            chosen.add(variant_id)
    from backend.app.cnv.evaluate import COMMON_FREQUENCY

    return CandidateScope("CNV", COMMON_FREQUENCY, frozenset(chosen), total, len(chosen), counts["COMMON"], counts["NO_EXON"],
                          counts["OUTSIDE_PANEL"], len(panel or ()))


def disclosure(db, analysis_id, left_out: dict, elsewhere=()) -> str:
    """Calls of the file that no person decided on: named in the report, so that they are not taken for absent."""
    from backend.app.infrastructure.db.models import Analysis

    scope = cnv_scope(db, db.get(Analysis, analysis_id))
    text = ""
    if scope.excluded_common:
        text += f" {scope.excluded_common} copy-number call(s) that are common in the population were not assessed further."
    if scope.excluded_consequence:
        text += f" {scope.excluded_consequence} copy-number call(s) without an exon or a region known for dosage effects were not assessed further."
    if scope.excluded_outside_panel:
        text += f" {scope.excluded_outside_panel} copy-number call(s) outside the selected gene panels were not assessed."
    filtered = int(left_out.get("FILTERED_BY_THE_CALLER") or 0)
    if filtered:
        text += f" {filtered} copy-number call(s) that the caller marked as unreliable were not assessed."
    unread = sum(int(v) for k, v in left_out.items() if k in {"DIRECTION_UNKNOWN", "END_UNKNOWN", "END_BEFORE_START"})
    if unread:
        text += f" {unread} copy-number record(s) could not be read (no end, or not clear whether loss or gain) and were not assessed."
    other = int(left_out.get("OTHER_STRUCTURAL_VARIANT") or 0)
    if other and "REARRANGEMENT" not in elsewhere:
        text += f" {other} structural record(s) of other kinds (for example inversions) were not interpreted."
    return text
