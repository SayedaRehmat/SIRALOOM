"""The reviewer's class for a changed chromosome. The proposal comes from published lists; a person can choose another class with a basis."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from backend.app.gene_copies.workflow import CRITERION, FRAMEWORK
from backend.app.infrastructure.db.models import Analysis, Annotation, Classification, User, WorkflowStep
from backend.app.platform.workflows import is_gene_copies
from backend.app.review import entries
from backend.app.review.entries import Scheme, save
from backend.app.review.service import ReviewError, _require_analysis_variant, require_reviewer

CLASSES = ("PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "LIKELY_BENIGN", "BENIGN")
SCHEME = Scheme("class", "GENE_COPY_CLASS_SAVED", FRAMEWORK)


def statements(db, analysis_id: UUID) -> dict:
    """The whole result of the analysis: what was measured, how, and what it means."""
    steps = dict(db.execute(select(WorkflowStep.step_id, WorkflowStep.metadata_json).where(WorkflowStep.analysis_id == analysis_id)).all())
    return {"source": (steps.get("normalize") or {}).get("source"), "statements": (steps.get("acmg_assessment") or {}).get("statements") or []}


def details(db, analysis: Analysis, variant_id: UUID) -> dict:
    _require_analysis_variant(db, analysis, variant_id)
    normalized = db.scalar(select(Annotation.payload["normalized"]).where(
        Annotation.analysis_id == analysis.id, Annotation.variant_id == variant_id).limit(1)) or {}
    current = entries.current(db, analysis.id, variant_id)
    entry = next((e for e in (entries.entry_of(r, SCHEME) for r in entries.rows(db, analysis.id, variant_id)) if e), None)
    return {"variant_id": str(variant_id), "gene": (normalized.get("gene") or {}).get("symbol"), "name": normalized.get("allele_name"),
            "reference": (normalized.get("gene_copies") or {}).get("source"), "entry": entry, "classes": list(CLASSES), **statements(db, analysis.id),
            "review_status": current.review_status if current else None, "review_version": current.review_version if current else None}


def save_class(db, *, analysis_id: UUID, variant_id: UUID, reviewer: User, expected_version: int, chosen: str, basis: str, reason: str) -> Classification:
    require_reviewer(reviewer)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None or not is_gene_copies(analysis):
        raise ReviewError("This is not an analysis of SMN1 or the alpha-globin genes")
    if chosen not in CLASSES:
        raise ReviewError("Choose one of the five classes")
    return save(db, analysis=analysis, variant_id=variant_id, reviewer=reviewer, expected_version=expected_version, reason=reason, scheme=SCHEME,
                entries=[(CRITERION, chosen, basis)], judge=lambda _variant, given: (given[CRITERION], {}))
