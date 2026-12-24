"""Archiving a finished analysis: the bulk rows that can be calculated again are removed, the medical record stays.

Kept: the original file, the normalized file and its list of variants with genotypes, every variant that was a
candidate, was classified or has evidence (with annotation and population data), evidence, criteria,
classifications, reports, resource versions and the audit trail. Removed: annotation and population rows of all
other variants, and the raw provider responses. A small record of every removed variant keeps the laboratory's own
"seen in N cases" counts the same. A reanalysis starts again from annotation.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import delete, insert, literal, or_, select, tuple_, union

from backend.app.infrastructure.db.models import (
    Analysis, AnalysisPartition, Annotation, ArchivedVariant, Artifact, Case, Classification, Evidence,
    PopulationObservation, ReportabilityDecision, SecondaryFindingDecision,
)

FINISHED = ("SUCCEEDED", "CANCELLED", "FAILED")
IN_WORK = ("QUEUED", "RUNNING", "CANCEL_REQUESTED", "CREATED", "BLOCKED", "RESOURCE_FAILURE")
VARIANTS_PER_COMMIT = 5000


class ArchiveError(ValueError):
    """The analysis may not be archived; the message says why."""


def is_archived(analysis) -> bool:
    return bool(getattr(analysis, "archive", None))


def variant_analysis_pairs(variant_ids):
    """(variant_id, analysis_id) for the given variants over all analyses, archived ones included."""
    return union(
        select(Annotation.variant_id, Annotation.analysis_id).where(Annotation.variant_id.in_(variant_ids)),
        select(ArchivedVariant.variant_id, ArchivedVariant.analysis_id).where(ArchivedVariant.variant_id.in_(variant_ids)),
    ).subquery()


def request_archive(db, analysis, *, actor_type: str, actor_id: str) -> dict:
    """Check and mark the analysis; the removal itself is done by ``remove_bulk_rows`` in a worker."""
    from backend.app.infrastructure.audit.service import AuditService

    db.refresh(analysis, with_for_update=True)
    if is_archived(analysis):
        return analysis.archive
    if str(analysis.status) not in FINISHED:
        raise ArchiveError("Only a finished analysis can be archived: signed out, cancelled or failed.")
    if db.scalar(select(Analysis.id).where(Analysis.parent_analysis_id == analysis.id, Analysis.status.in_(IN_WORK)).limit(1)):
        raise ArchiveError("A reanalysis of this analysis has not finished yet.")
    analysis.archive = {"status": "REQUESTED", "at": datetime.now(timezone.utc).isoformat(), "by": actor_id}
    AuditService(db).record(
        event_type="ANALYSIS_ARCHIVE_REQUESTED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type=actor_type,
        actor_id=actor_id, subject_type="ANALYSIS", subject_id=str(analysis.id), operation="ARCHIVE",
        reason="Remove rows that can be calculated again; the medical record is kept.")
    return analysis.archive


def _kept_variants(db, analysis) -> set[UUID] | None:
    """Variants of the medical record; None when the laboratory interprets every variant (then all are kept)."""
    kept: set[UUID] = set()
    for model in (Classification, Evidence, ReportabilityDecision, SecondaryFindingDecision):
        kept.update(v for v in db.scalars(select(model.variant_id).where(model.analysis_id == analysis.id).distinct()) if v)
    if str(analysis.status) == "SUCCEEDED":
        from backend.app.domain.candidate_scope import compute_candidate_scope

        scope = compute_candidate_scope(db, analysis)
        if scope.variant_ids is None:
            return None
        kept.update(scope.variant_ids)
    return kept


def remove_bulk_rows(db, analysis_id: UUID, *, until: float | None = None) -> dict:
    """Remove the bulk rows of a marked analysis. Safe to repeat: an interrupted run simply continues.

    ``until`` (time.monotonic): stop between two batches after this moment and answer MORE."""
    from backend.app.domain.storage_profiles import artifact_store_for_uri
    from backend.app.infrastructure.audit.service import AuditService

    analysis = db.get(Analysis, analysis_id)
    if analysis is None or not is_archived(analysis) or analysis.archive.get("status") == "DONE":
        return {"analysis_id": str(analysis_id), "status": "NOTHING_TO_DO"}
    record = dict(analysis.archive)
    if "kept" not in record:
        # Decided once and before anything is removed.
        variants = _kept_variants(db, analysis)
        record["kept"] = "ALL" if variants is None else sorted(str(v) for v in variants)
        analysis.archive = record
        db.commit()
    keep_all = record["kept"] == "ALL"
    kept = set() if keep_all else {UUID(v) for v in record["kept"]}
    removed = {"annotations": 0, "population_observations": 0, "responses": 0, "response_bytes": 0}
    last = None
    while not keep_all:
        if until is not None and time.monotonic() > until:
            return {"analysis_id": str(analysis_id), "status": "MORE", **removed}
        # In the order in which the rows were written, so in the order of the disk: by variant id every row of a genome was
        # somewhere else on the disk (measured: about 250 variants a second; a genome would have taken five hours).
        page = select(Annotation.created_at, Annotation.id, Annotation.variant_id).where(Annotation.analysis_id == analysis_id)
        if last is not None:
            page = page.where(tuple_(Annotation.created_at, Annotation.id) > tuple_(
                literal(last[0], Annotation.created_at.type), literal(last[1], Annotation.id.type)))
        found = db.execute(page.order_by(Annotation.created_at, Annotation.id).limit(VARIANTS_PER_COMMIT)).all()
        if not found:
            break
        last = found[-1]
        batch = list({row[2] for row in found} - kept)
        if not batch:
            continue
        known = set(db.scalars(select(ArchivedVariant.variant_id).where(
            ArchivedVariant.analysis_id == analysis_id, ArchivedVariant.variant_id.in_(batch))))
        new = [{"variant_id": v, "analysis_id": analysis_id} for v in batch if v not in known]
        if new:
            db.execute(insert(ArchivedVariant).values(new))
        for name, model in (("population_observations", PopulationObservation), ("annotations", Annotation)):
            removed[name] += db.execute(delete(model).where(
                model.analysis_id == analysis_id, model.variant_id.in_(batch)).execution_options(
                synchronize_session=False)).rowcount
        db.commit()
    organization_id = db.scalar(select(Case.organization_id).where(Case.id == analysis.case_id))
    for artifact in db.scalars(select(Artifact).where(
            Artifact.analysis_id == analysis_id, Artifact.artifact_type == "ANNOTATION_PROVIDER_RESPONSE")).all():
        if (artifact.metadata_json or {}).get("archived_at"):
            continue
        shared = db.scalar(select(literal(1)).where(Artifact.storage_uri == artifact.storage_uri, Artifact.id != artifact.id).limit(1))
        if not shared:
            artifact_store_for_uri(db, organization_id=organization_id, storage_uri=artifact.storage_uri).delete(artifact.storage_uri)
            removed["responses"] += 1
            removed["response_bytes"] += int(artifact.size_bytes or 0)
        # The row stays: its checksum is part of the provenance.
        artifact.metadata_json = {**(artifact.metadata_json or {}), "archived_at": datetime.now(timezone.utc).isoformat()}
        db.commit()
    # A new object: changing the saved one in place is not noticed, and the page showed "requested" for up to an hour.
    analysis.archive = {**record, "status": "DONE", "finished_at": datetime.now(timezone.utc).isoformat(), "removed": removed,
                        "kept_variants": "ALL" if keep_all else len(kept)}
    AuditService(db).record(
        event_type="ANALYSIS_ARCHIVED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SYSTEM",
        actor_id="archive", subject_type="ANALYSIS", subject_id=str(analysis.id), operation="ARCHIVE",
        after_state={"kept_variants": len(kept), "removed": removed})
    db.commit()
    return {"analysis_id": str(analysis_id), "status": "DONE", **removed, "kept_variants": len(kept)}


def archive_public(archive: dict | None) -> dict | None:
    """The archive record without the list of kept variants."""
    return None if not archive else {k: v for k, v in archive.items() if k != "kept"}


def due_analyses(db, after_days: int, limit: int = 20) -> list:
    """Finished analyses older than the laboratory's limit (0 = never automatically)."""
    if after_days <= 0:
        return []
    before = datetime.now(timezone.utc) - timedelta(days=after_days)
    return list(db.scalars(select(Analysis).where(
        Analysis.status.in_(FINISHED), Analysis.archive.is_(None), or_(
            Analysis.completed_at < before, Analysis.completed_at.is_(None) & (Analysis.created_at < before)),
        select(AnalysisPartition.id).where(AnalysisPartition.analysis_id == Analysis.id).exists(),
    ).order_by(Analysis.created_at).limit(limit)))


def reclaim_space(engine) -> None:
    """Make the space of the removed rows usable for the next cases (PostgreSQL)."""
    from sqlalchemy import text

    if engine.dialect.name != "postgresql":
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        for table in ("annotations", "population_observations"):
            connection.execute(text(f"VACUUM {table}"))
