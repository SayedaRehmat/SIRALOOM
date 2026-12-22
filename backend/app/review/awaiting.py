"""Variants with evidence but no class: what the reviewer should open first, with the class the evidence points to.

When a source is missing or a criterion waits for a person, no class is recorded. The variant must still be seen:
this list shows the class that the criteria proposed so far would give under ACMG/AMP 2015. It is computed for
display only. Nothing is stored, no class is proposed or approved, and it cannot reach a report.
"""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import select

from backend.app.acmg.combination_method import STANDARD_ACMG
from backend.app.acmg.engine import ACMGEngine, CriterionAssessment

_ORDER = {"PATHOGENIC": 0, "LIKELY_PATHOGENIC": 1, "CONFLICTING": 2, "VUS": 3, "LIKELY_BENIGN": 4, "BENIGN": 5}


def suggested_class(criteria: list[dict]) -> str | None:
    """None when the variant's expert panel combines criteria in a way this engine does not carry out."""
    if not criteria or any((c.get("combination_method") or STANDARD_ACMG) != STANDARD_ACMG for c in criteria):
        return None
    try:
        result = ACMGEngine().classify([
            CriterionAssessment(criterion=c["criterion"], strength=c["strength"], direction=c["direction"]) for c in criteria])
    except (KeyError, ValueError):
        return None
    return "CONFLICTING" if result.state == "REQUIRES_REVIEW" else result.classification


def awaiting_decision(db, analysis_id: UUID, *, limit: int = 50) -> dict:
    from backend.app.infrastructure.db.models import ACMGAssessment, Annotation, Classification, Variant

    classified = select(Classification.variant_id).where(Classification.analysis_id == analysis_id)
    criteria: dict[UUID, list[dict]] = defaultdict(list)
    for variant_id, criterion, detail in db.execute(select(
        ACMGAssessment.variant_id, ACMGAssessment.criterion, ACMGAssessment.automated_assessment,
    ).where(ACMGAssessment.analysis_id == analysis_id, ACMGAssessment.state == "PROPOSED",
            ACMGAssessment.variant_id.not_in(classified)).order_by(ACMGAssessment.criterion)):
        detail = detail or {}
        criteria[variant_id].append({"criterion": criterion, "strength": detail.get("strength"), "direction": detail.get("direction"),
                                     "combination_method": detail.get("combination_method")})
    ranked = sorted(((vid, suggested_class(rows), rows) for vid, rows in criteria.items()),
                    key=lambda r: (_ORDER.get(r[1] or "CONFLICTING", 2), -len(r[2]), str(r[0])))
    shown = ranked[:limit]
    ids = [vid for vid, _, _ in shown]
    variants = {v.id: v for v in db.scalars(select(Variant).where(Variant.id.in_(ids)))} if ids else {}
    genes: dict[UUID, str | None] = {}
    for variant_id, payload in db.execute(select(Annotation.variant_id, Annotation.payload).where(
            Annotation.analysis_id == analysis_id, Annotation.variant_id.in_(ids)).order_by(Annotation.created_at)) if ids else ():
        from backend.app.reporting.variant_report import annotation_display_fields

        gene = annotation_display_fields((payload or {}).get("normalized") or {})[0]
        genes[variant_id] = str(gene) if gene else genes.get(variant_id)
    return {"total": len(ranked), "items": [{
        "variant_id": str(vid), "gene": genes.get(vid), "chromosome": variants[vid].chromosome, "position": variants[vid].position,
        "reference": variants[vid].reference, "alternate": variants[vid].alternate, "suggested_class": suggestion,
        "criteria": [{"criterion": c["criterion"], "strength": c["strength"]} for c in rows],
    } for vid, suggestion, rows in shown if vid in variants]}
