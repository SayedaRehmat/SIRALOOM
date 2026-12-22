"""The laboratory's own history of a variant: earlier signed classifications and how often it was seen.

Every clinical laboratory keeps an internal variant database. Before classifying a variant, the
scientist checks whether the lab has already classified it (and how, when, in which case), and how
many of the lab's cases carry it: a variant seen in many unrelated cases is either common in the
lab's population or a recurrent technical artefact. Commercial interpretation platforms show both.

SIRALOOM variant identifiers are stable across analyses (a UUID derived from the canonical
build/chrom/pos/ref/alt key), so both questions are answered from the organization's own records.
Only approved FINAL classifications count as the lab's prior classification.
"""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def lab_history(db: Session, analysis_id: UUID, variant_ids: list[UUID] | None = None) -> dict[str, dict]:
    """Per variant: the lab's latest signed classification elsewhere, and the number of other cases carrying it."""
    from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Classification
    from backend.app.domain.analysis_archive import variant_analysis_pairs

    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return {}
    case = db.get(Case, analysis.case_id)
    if case is None:
        return {}
    if variant_ids is None:
        variant_ids = list(db.scalars(
            select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id).distinct()
        ).all())
    if not variant_ids:
        return {}
    history: dict[str, dict] = {str(v): {"lab_case_count": 0, "lab_prior_classifications": []} for v in variant_ids}

    for start in range(0, len(variant_ids), 1000):
        chunk = variant_ids[start:start + 1000]
        seen = variant_analysis_pairs(chunk)
        counts = db.execute(
            select(seen.c.variant_id, func.count(func.distinct(Analysis.case_id)))
            .join(Analysis, Analysis.id == seen.c.analysis_id)
            .join(Case, Case.id == Analysis.case_id)
            .where(Case.organization_id == case.organization_id,
                   Analysis.case_id != analysis.case_id)
            .group_by(seen.c.variant_id)
        ).all()
        for variant_id, n in counts:
            history[str(variant_id)]["lab_case_count"] = int(n)

        prior = db.execute(
            select(Classification, Case.case_identifier)
            .join(Analysis, Analysis.id == Classification.analysis_id)
            .join(Case, Case.id == Analysis.case_id)
            .where(Classification.variant_id.in_(chunk), Case.organization_id == case.organization_id,
                   Classification.analysis_id != analysis_id, Classification.state == "FINAL",
                   Classification.review_status == "APPROVED")
            .order_by(Classification.approved_at.desc().nullslast(), Classification.created_at.desc())
        ).all()
        seen: dict[str, set] = defaultdict(set)
        for classification, case_identifier in prior:
            key = str(classification.variant_id)
            if classification.analysis_id in seen[key]:
                continue  # latest version per analysis only
            seen[key].add(classification.analysis_id)
            history[key]["lab_prior_classifications"].append({
                "classification": classification.result,
                "case_identifier": case_identifier,
                "analysis_id": str(classification.analysis_id),
                "specification_id": classification.specification_id,
                "specification_version": classification.specification_version,
                "approved_at": classification.approved_at.isoformat() if classification.approved_at else None,
            })
    for item in history.values():
        prior = item["lab_prior_classifications"]
        item["lab_prior_classification"] = prior[0]["classification"] if prior else None
        item["lab_prior_classification_conflict"] = len({p["classification"] for p in prior}) > 1
    return history
