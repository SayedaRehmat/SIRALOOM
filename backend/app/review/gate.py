"""Whether the classification review gate of an analysis is complete."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import get_analysis_variant_ids
from backend.app.domain.candidate_scope import compute_candidate_scope
from backend.app.domain.variant_manifest import outside_manifest
from backend.app.infrastructure.db.models import Analysis, Classification


def classification_gate_complete(db: Session, analysis_id: UUID) -> bool:
    """True when every variant in the interpretation scope has an approved, final classification
    or was set aside by a reviewer.

    The same scope decides which variants the ACMG step assesses and which the report requires,
    so the workflow is resumed exactly when the report gate can be met.
    """
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return False
    scope = compute_candidate_scope(db, analysis)
    latest: dict[UUID, Classification] = {}
    db.flush()
    for row in db.scalars(select(Classification).where(Classification.analysis_id == analysis_id)):
        if row.variant_id not in latest or row.version > latest[row.variant_id].version:
            latest[row.variant_id] = row
    if scope.variant_ids is None:
        manifest = get_analysis_variant_ids(analysis, db)
        required = set(latest) if manifest is None else manifest
    else:
        # Only the partitions that hold candidates are opened, not the list of a whole genome.
        required = set(scope.variant_ids) - (outside_manifest(db, analysis, scope.variant_ids) or set())
    from backend.app.review.set_aside import set_aside_ids

    required = required - set_aside_ids(db, analysis_id)  # considered by a reviewer and not reported
    return all(
        v in latest and latest[v].review_status == "APPROVED" and latest[v].state == "FINAL"
        for v in required
    )
