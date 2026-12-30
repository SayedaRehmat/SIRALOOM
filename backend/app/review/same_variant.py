"""The laboratory gives a variant a new class: which finished cases of other patients have the same variant with another one?

Each of them gets an entry in the reanalysis inbox with both classes. Nothing changes in a case by itself; a person decides
whether the report must be corrected.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

TRIGGER = "LAB_CLASS_UPDATE"
_GROUP = {"PATHOGENIC": "disease", "LIKELY_PATHOGENIC": "disease", "BENIGN": "harmless", "LIKELY_BENIGN": "harmless"}


def group(result: str | None) -> str:
    return _GROUP.get(str(result or "").upper(), "uncertain")


def tell_other_patients(db, *, analysis, variant, result: str) -> int:
    """Call after the approval, before the commit. Returns how many cases of other patients were put into the inbox."""
    from backend.app.domain.candidate_scope import KNOWN_DISEASE
    from backend.app.domain.case_change import create_case_change_candidates
    from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Classification, ReanalysisCandidate, ReanalysisChangeEvent
    from backend.app.review.awaiting import display_fields

    organization = db.scalar(select(Case.organization_id).where(Case.id == analysis.case_id))
    # An earlier message about this variant from the same case is out of date now.
    for row in db.scalars(select(ReanalysisCandidate).join(ReanalysisChangeEvent, ReanalysisChangeEvent.id == ReanalysisCandidate.change_event_id).where(
            ReanalysisCandidate.organization_id == organization, ReanalysisCandidate.trigger_type == TRIGGER, ReanalysisCandidate.status == "PENDING",
            ReanalysisCandidate.child_analysis_id.is_(None), ReanalysisChangeEvent.metadata_json["variant_id"].as_string() == str(variant.id),
            ReanalysisChangeEvent.metadata_json["source_case_id"].as_string() == str(analysis.case_id))):
        row.status = "NOT_NEEDED"

    newest: dict[UUID, Analysis] = {}
    known: dict[UUID, bool] = {}
    for other, call, facts in db.execute(select(Analysis, Annotation.sample_call, Annotation.scope_facts).join(Annotation, Annotation.analysis_id == Analysis.id)
                                         .join(Case, Case.id == Analysis.case_id).where(
            Annotation.variant_id == variant.id, Case.organization_id == organization, Analysis.case_id != analysis.case_id, Analysis.status == "SUCCEEDED")
            .order_by(Analysis.analysis_version)):
        if isinstance(call, dict) and call.get("selected_alt_dosage") == 0:
            continue                       # only a relative in the same file has it
        newest[other.case_id] = other
        known[other.id] = bool((facts or {}).get(KNOWN_DISEASE))
    if not newest:
        return 0
    earlier: dict[UUID, str] = {}
    for row in db.scalars(select(Classification).where(Classification.variant_id == variant.id, Classification.review_status == "APPROVED",
                                                       Classification.analysis_id.in_([a.id for a in newest.values()])).order_by(Classification.version)):
        earlier[row.analysis_id] = str(row.result)
    shown = display_fields(db, analysis.id, [variant.id]).get(variant.id) or {}
    change = str(shown.get("coding_change") or "").rsplit(":", 1)[-1] or f"{variant.chromosome}:{variant.position}"
    name = " ".join(filter(None, (shown.get("gene"), change)))
    words = lambda code: str(code).replace("_", " ").capitalize() if str(code).upper() != "VUS" else "VUS"  # noqa: E731
    count = 0
    for case_id, other in newest.items():
        before = earlier.get(other.id)
        # Closed without a class: only news when it causes disease, and ClinVar did not say so already when the case was closed.
        if group(before) == group(result) if before else (group(result) != "disease" or known[other.id]):
            continue
        rows = create_case_change_candidates(
            db, case=db.get(Case, case_id), trigger_type=TRIGGER,
            reason=(f"Your laboratory now classifies {name} as {words(result)}. " + (f"In this case it was approved as {words(before)}." if before else "In this case it has no class.")),
            metadata={"variant_id": str(variant.id), "source_case_id": str(analysis.case_id), "source_analysis_id": str(analysis.id), "result": str(result), "before": before})
        for row in rows:
            if row.status == "NOT_NEEDED" and row.acted_at is None:
                row.status = "PENDING"     # the class went back to one that was announced before
            row.changes = [{"variant_id": str(variant.id), "gene": shown.get("gene"), "coding_change": change, "change": "LAB_CLASS", "name": None, "old": before, "new": str(result)}]
            row.changed_variants = 1
        count += bool(rows)
    return count
