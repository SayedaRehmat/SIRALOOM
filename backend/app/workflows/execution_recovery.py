"""Recover analyses whose worker execution ended without finishing the workflow.

Celery redelivery recovers an execution only when the broker still holds the
unacknowledged message. A worker restart during a deployment can lose that
message, which left analyses RUNNING (or CANCEL_REQUESTED) indefinitely: no
worker owned them, and a cancellation was never finalized because only a
running worker observes it.

The recovery scheduler calls :func:`recover_abandoned_execution` only while it
holds the analysis execution advisory lock. A worker holds that lock for the
whole execution, so acquiring it proves that no worker is executing the
analysis. The stale-activity window additionally covers the short interval in
which a Celery retry is waiting for its countdown.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.domain.enums import AnalysisStatus, StepStatus
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import (
    Analysis,
    AnalysisDispatch,
    AnalysisPartition,
    WorkflowStep,
)

RECOVERY_ACTOR = "execution-recovery"


def last_execution_activity(db: Session, analysis: Analysis) -> datetime | None:
    """Latest durable sign of progress for an analysis execution."""
    candidates = [
        analysis.started_at,
        db.scalar(select(func.max(WorkflowStep.updated_at)).where(WorkflowStep.analysis_id == analysis.id)),
        db.scalar(select(func.max(WorkflowStep.last_heartbeat)).where(WorkflowStep.analysis_id == analysis.id)),
        db.scalar(select(func.max(AnalysisPartition.updated_at)).where(AnalysisPartition.analysis_id == analysis.id)),
    ]
    values = [value for value in candidates if value is not None]
    return max(values) if values else None


def _idle_seconds(activity: datetime | None, now: datetime) -> int | None:
    if activity is None:
        return None
    if activity.tzinfo is None and now.tzinfo is not None:
        activity = activity.replace(tzinfo=now.tzinfo)
    return int((now - activity).total_seconds())


def recover_abandoned_execution(
    db: Session,
    analysis_id: UUID,
    *,
    now: datetime,
    stale_after: timedelta,
) -> dict | None:
    """Finalize a pending cancellation or queue a resumed execution.

    The caller must hold the analysis execution advisory lock. Returns the
    action taken, or None when the analysis needs no recovery.
    """
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        return None
    status = str(analysis.status)
    if status not in {AnalysisStatus.RUNNING.value, AnalysisStatus.CANCEL_REQUESTED.value}:
        db.rollback()
        return None
    idle_seconds = _idle_seconds(last_execution_activity(db, analysis), now)
    if idle_seconds is not None and idle_seconds < stale_after.total_seconds():
        db.rollback()
        return None

    if status == AnalysisStatus.CANCEL_REQUESTED.value:
        cancelled_steps = []
        for step in db.scalars(
            select(WorkflowStep).where(
                WorkflowStep.analysis_id == analysis_id,
                WorkflowStep.status.in_([StepStatus.RUNNING, StepStatus.RETRYING, StepStatus.PENDING]),
            ).with_for_update()
        ).all():
            step.status = StepStatus.CANCELLED
            step.updated_at = now
            cancelled_steps.append(step.step_id)
        for partition in db.scalars(
            select(AnalysisPartition).where(
                AnalysisPartition.analysis_id == analysis_id,
                AnalysisPartition.status == "RUNNING",
            ).with_for_update()
        ).all():
            partition.status = "READY"
            partition.lease_owner = None
            partition.lease_token = None
            partition.lease_expires_at = None
            partition.updated_at = now
        analysis.status = AnalysisStatus.CANCELLED
        analysis.completed_at = now
        AuditService(db).record(
            event_type="WORKFLOW_CANCELLED",
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            actor_type="SYSTEM",
            actor_id=RECOVERY_ACTOR,
            reason=(
                "Cancellation requested by a user; no worker was executing the analysis, "
                "so the cancellation was finalized by execution recovery."
            ),
            payload={"cancelled_steps": cancelled_steps, "idle_seconds": idle_seconds},
        )
        db.commit()
        return {"analysis_id": str(analysis_id), "action": "CANCELLED", "idle_seconds": idle_seconds}

    # RUNNING with no live worker: release the interrupted execution's steps,
    # partitions and resource records exactly as Celery redelivery does, then
    # hand the analysis to a new durable dispatch generation.
    db.rollback()
    from backend.app.workflows.variant import recover_interrupted_execution

    recover_interrupted_execution(db, analysis_id)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None or str(analysis.status) != AnalysisStatus.RUNNING.value:
        db.rollback()
        return None
    previous_task_id = analysis.queue_task_id
    next_generation = (
        db.scalar(
            select(func.coalesce(func.max(AnalysisDispatch.dispatch_generation), 0)).where(
                AnalysisDispatch.analysis_id == analysis_id
            )
        )
        or 0
    ) + 1
    dispatch = AnalysisDispatch(
        id=uuid4(),
        analysis_id=analysis_id,
        dispatch_generation=next_generation,
        status="PENDING",
        task_id=None,
        attempts=0,
        last_error=None,
        published_at=None,
    )
    db.add(dispatch)
    analysis.status = AnalysisStatus.QUEUED
    analysis.queue_task_id = str(dispatch.id)
    AuditService(db).record(
        event_type="ANALYSIS_EXECUTION_RECOVERED",
        case_id=analysis.case_id,
        analysis_id=analysis.id,
        actor_type="SYSTEM",
        actor_id=RECOVERY_ACTOR,
        operation="RECOVER_ABANDONED_EXECUTION",
        reason="No worker was executing the running analysis; it was queued to resume from its durable state.",
        payload={
            "previous_task_id": previous_task_id,
            "replacement_dispatch_id": str(dispatch.id),
            "dispatch_generation": next_generation,
            "idle_seconds": idle_seconds,
        },
    )
    db.commit()
    return {
        "analysis_id": str(analysis_id),
        "action": "REQUEUED",
        "dispatch_id": str(dispatch.id),
        "idle_seconds": idle_seconds,
    }
