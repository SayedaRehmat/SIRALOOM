"""How often the laboratory agreed with SIRALOOM, from the decisions that are stored anyway.

Counted are variants with an approved class in the newest finished or open analysis of each case. A criterion that nobody
looked at before the class was approved is counted apart: silence is no agreement.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import select

from backend.app.infrastructure.db.bulk import chunks

OUTCOMES = ("same", "other_strength", "rejected", "not_looked_at", "added")


def outcome(state: str, automated: dict | None, final: dict | None) -> str | None:
    automated, final = automated or {}, final or {}
    proposed = str(automated.get("status") or "").upper() in {"PROPOSED", "MET"} and bool(automated.get("strength"))
    if not proposed:
        return "added" if state in {"ACCEPTED", "MODIFIED"} else None
    if state == "REJECTED":
        return "rejected"
    if state in {"ACCEPTED", "MODIFIED"}:
        return "same" if str(final.get("strength") or automated["strength"]).upper() == str(automated["strength"]).upper() else "other_strength"
    return "not_looked_at"


def laboratory_agreement(db, organization_id, access) -> dict[str, Any]:
    """``access``: which cases the reader may see (case_access_predicate)."""
    from backend.app.application.known_patients import agreement
    from backend.app.infrastructure.db.models import ACMGAssessment, Analysis, Case, Classification
    from backend.app.review.awaiting import suggested_class

    newest = {case_id: analysis_id for case_id, analysis_id in db.execute(select(Analysis.case_id, Analysis.id).join(Case, Case.id == Analysis.case_id).where(
        Case.organization_id == organization_id, access, Analysis.status.in_(("SUCCEEDED", "REQUIRES_REVIEW"))).order_by(Analysis.analysis_version))}
    approved: dict[tuple, str] = {}
    for batch in chunks(list(newest.values()), 1_000):
        for analysis_id, variant_id, result, status in db.execute(select(Classification.analysis_id, Classification.variant_id, Classification.result, Classification.review_status)
                                                                  .where(Classification.analysis_id.in_(batch)).order_by(Classification.version)):
            approved.pop((analysis_id, variant_id), None)      # the newest version counts, also when it was opened again
            if status == "APPROVED":
                approved[analysis_id, variant_id] = str(result)
    by_criterion: dict[str, Counter] = defaultdict(Counter)
    automatic: dict[tuple, list[dict]] = defaultdict(list)
    for batch in chunks(sorted({a for a, _ in approved}, key=str), 500):
        variants = {v for a, v in approved if a in set(batch)}
        for part in chunks(list(variants), 1_000):
            for analysis_id, variant_id, criterion, state, automated, final in db.execute(select(
                    ACMGAssessment.analysis_id, ACMGAssessment.variant_id, ACMGAssessment.criterion, ACMGAssessment.state,
                    ACMGAssessment.automated_assessment, ACMGAssessment.final_assessment).where(
                    ACMGAssessment.analysis_id.in_(batch), ACMGAssessment.variant_id.in_(part))):
                if (analysis_id, variant_id) not in approved:
                    continue
                if found := outcome(state, automated, final):
                    by_criterion[criterion][found] += 1
                    if found != "added":
                        automatic[analysis_id, variant_id].append({"criterion": criterion, "strength": automated["strength"], "combination_method": automated.get("combination_method"), "combining_rules": automated.get("combining_rules"),
                                                                   "direction": "BENIGN" if criterion.startswith("B") else "PATHOGENIC"})
    classes = Counter(agreement({"UNCERTAIN_SIGNIFICANCE": "VUS"}.get(result, result), suggested_class(automatic[key])) for key, result in approved.items())
    return {
        "cases": len({a for a, _ in approved}), "variants": len(approved),
        "classes": {k: classes[k] for k in ("SAME", "SAME_SIDE", "DIFFERENT", "OPPOSITE")},
        "criteria": [{"criterion": c, **{k: by_criterion[c][k] for k in OUTCOMES}} for c in sorted(by_criterion)],
    }
