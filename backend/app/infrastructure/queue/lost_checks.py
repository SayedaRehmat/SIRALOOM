"""Checks of uploaded files and gene rankings that say "running" although their worker is gone.

A killed worker leaves the record as it was, and the queue gives the message out again only after an hour (Redis), or not
at all when its copy was answered before. Who works on such a job holds a lock in the database; a free lock proves that
nobody does.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select


def lost_validations(db, *, idle_minutes: int = 5) -> list[UUID]:
    """Set back to PENDING; the caller publishes them again under the same number."""
    from backend.app.infrastructure.db.models import Artifact, ArtifactValidationDispatch

    limit = datetime.now(timezone.utc) - timedelta(minutes=max(1, idle_minutes))
    lost = []
    for dispatch_id in list(db.scalars(select(ArtifactValidationDispatch.id).where(
            ArtifactValidationDispatch.status.in_(("RUNNING", "RETRYING")), ArtifactValidationDispatch.updated_at < limit))):
        row = db.scalar(select(ArtifactValidationDispatch).where(ArtifactValidationDispatch.id == dispatch_id)
                        .with_for_update(skip_locked=True).execution_options(populate_existing=True))
        # The check holds the row of its file from the beginning to the end.
        free = row is not None and row.status in {"RUNNING", "RETRYING"} and db.scalar(
            select(Artifact.id).where(Artifact.id == row.artifact_id).with_for_update(skip_locked=True)) is not None
        if free:
            row.status, row.task_id = "PENDING", None
            row.last_error = "The worker stopped during this check; it is started again."
            lost.append(row.id)
        db.commit()
    return lost


def lost_rankings(db, *, idle_minutes: int = 5) -> list[UUID]:
    """Runs to send again. The run counts how often that happened and gives up by itself."""
    from backend.app.infrastructure.db.one_at_a_time import nobody_has_the_job
    from backend.app.infrastructure.db.phenotype_prioritisation import PhenotypePrioritisationRun

    limit = datetime.now(timezone.utc) - timedelta(minutes=max(1, idle_minutes))
    lost = []
    for run_id in list(db.scalars(select(PhenotypePrioritisationRun.id).where(
            PhenotypePrioritisationRun.status == "RUNNING", PhenotypePrioritisationRun.created_at < limit))):
        if nobody_has_the_job(db, "phenotype-run", run_id):
            lost.append(run_id)
        db.commit()
    return lost
