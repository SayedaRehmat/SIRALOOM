"""The laboratory's own history of a variant: earlier signed classifications and how often it was seen.

Every clinical laboratory keeps an internal variant database. Before classifying a variant, the
scientist checks whether the lab has already classified it (and how, when, in which case), and how
many of the lab's cases carry it: a variant seen in many unrelated cases is either common in the
lab's population or a recurrent technical artifact. Commercial interpretation platforms show both.

SIRALOOM variant identifiers are stable across analyses (a UUID derived from the canonical
build/chrom/pos/ref/alt key), so both questions are answered from the organization's own records.
Only approved FINAL classifications count as the lab's prior classification.
"""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def _written_reasons(db: Session, classification) -> dict[str, str]:
    from backend.app.infrastructure.db.models import ACMGAssessment

    rows = db.execute(select(ACMGAssessment.criterion, ACMGAssessment.final_assessment).where(
        ACMGAssessment.analysis_id == classification.analysis_id, ACMGAssessment.variant_id == classification.variant_id,
        ACMGAssessment.state.in_(("ACCEPTED", "MODIFIED"))))
    return {criterion: str(final["reason"]) for criterion, final in rows if isinstance(final, dict) and final.get("reason")}


def _earlier_decision(metadata: dict, *, same_case: bool, reasons: dict | None = None) -> dict:
    """What was decided then. The text written for one patient is offered again for that patient only."""
    reported = dict(metadata.get("reported") or {})
    if reported.get("inheritance"):
        reported["condition_inheritance"] = reported.pop("inheritance")  # the field name of the review form
    if same_case:
        reported["interpretation"] = metadata.get("interpretation_summary")
    else:
        reported.pop("recommendation", None)
    return {
        "criteria": [{"criterion": c.get("criterion"), "strength": c.get("strength"),
                      "reason": (reasons or {}).get(c.get("criterion"))} for c in metadata.get("criterion_snapshot") or []],
        "reported": {k: v for k, v in reported.items() if v},
    }


def patients_with_same_findings(db: Session, analysis, variant_id: UUID, present: dict[str, str]) -> tuple[int, tuple[tuple[str, int], ...]]:
    """Other patients of the laboratory with this variant, and how many of them have each finding of this patient.

    Numbers only, never who they are: the reader may not have access to those cases.
    """
    from backend.app.domain.analysis_archive import variant_analysis_pairs
    from backend.app.infrastructure.db.models import Analysis, Case, PedigreeMember, PhenotypeObservation

    if not present:
        return 0, ()
    seen = variant_analysis_pairs([variant_id])
    here = select(Case.organization_id).where(Case.id == analysis.case_id).scalar_subquery()
    cases = set(db.scalars(select(Analysis.case_id).join(seen, seen.c.analysis_id == Analysis.id).join(Case, Case.id == Analysis.case_id).where(
        Case.organization_id == here, Analysis.case_id != analysis.case_id, Analysis.status != "CANCELLED").distinct()))
    if not cases:
        return 0, ()
    relatives = select(PedigreeMember.id).where(PedigreeMember.case_id.in_(cases), PedigreeMember.is_proband.is_(False))
    rows = db.execute(select(PhenotypeObservation.hpo_id, func.count(func.distinct(PhenotypeObservation.case_id))).where(
        PhenotypeObservation.case_id.in_(cases), PhenotypeObservation.hpo_id.in_(present), PhenotypeObservation.phenotype_status == "PRESENT",
        PhenotypeObservation.subject_member_id.is_(None) | PhenotypeObservation.subject_member_id.not_in(relatives)).group_by(PhenotypeObservation.hpo_id)).all()
    return len(cases), tuple(sorted(((present[h], int(n)) for h, n in rows), key=lambda x: (-x[1], x[0])))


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
    variant_ids_given = variant_ids is not None and len(variant_ids) <= 50  # one variant or a short list, not the whole table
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
                   Analysis.case_id != analysis.case_id, Analysis.status != "CANCELLED")   # a wrong sample is no patient
            .group_by(seen.c.variant_id)
        ).all()
        for variant_id, n in counts:
            history[str(variant_id)]["lab_case_count"] = int(n)

        prior = db.execute(
            select(Classification, Case.case_identifier, Case.id)
            .join(Analysis, Analysis.id == Classification.analysis_id)
            .join(Case, Case.id == Analysis.case_id)
            .where(Classification.variant_id.in_(chunk), Case.organization_id == case.organization_id,
                   Classification.analysis_id != analysis_id, Classification.state == "FINAL",
                   Classification.review_status == "APPROVED", Analysis.status != "CANCELLED")
            .order_by(Classification.approved_at.desc().nullslast(), Classification.created_at.desc())
        ).all()
        seen: dict[str, set] = defaultdict(set)
        for classification, case_identifier, case_id in prior:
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
                "same_case": case_id == analysis.case_id,
                **_earlier_decision(classification.metadata_json or {}, same_case=case_id == analysis.case_id,
                                    reasons=_written_reasons(db, classification) if case_id == analysis.case_id and variant_ids_given else {}),
            })
    for item in history.values():
        prior = item["lab_prior_classifications"]
        item["lab_prior_classification"] = prior[0]["classification"] if prior else None
        item["lab_prior_classification_conflict"] = len({p["classification"] for p in prior}) > 1
    return history
