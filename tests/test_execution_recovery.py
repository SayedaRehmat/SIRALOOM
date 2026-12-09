"""Recovery of analyses that no worker executes (lost broker message after a restart)."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.domain.enums import AnalysisStatus, StepStatus
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    Analysis,
    AnalysisDispatch,
    AuditEvent,
    Case,
    Organization,
    User,
    WorkflowStep,
)
from backend.app.workflows.execution_recovery import recover_abandoned_execution

STALE = timedelta(minutes=15)


def _seed(tmp_path, status, *, idle):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'recovery.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org, user, case, analysis = uuid4(), uuid4(), uuid4(), uuid4()
    last = datetime.now(timezone.utc) - idle
    db.add(Organization(id=org, name="Recovery lab", external_identifier=str(org)))
    db.add(User(id=user, organization_id=org, external_subject=str(user), email=f"{user}@test.local",
                display_name="Recovery", role="ADMIN", status="ACTIVE"))
    db.add(Case(id=case, organization_id=org, case_identifier=f"REC-{case}", status="OPEN",
                clinical_context={}, language="en", created_by=user))
    db.flush()
    db.add(Analysis(id=analysis, case_id=case, parent_analysis_id=None, assay_id=None,
                    analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1", workflow_version="test",
                    status=status, queue_task_id="lost-task", reference_build="GRCh38", configuration={},
                    started_at=last, completed_at=None, created_by=user, analysis_version=1))
    for order, (step_id, step_status) in enumerate([
        ("validate_input", StepStatus.SUCCEEDED), ("normalize", StepStatus.RUNNING), ("annotate", StepStatus.PENDING),
    ]):
        db.add(WorkflowStep(id=uuid4(), analysis_id=analysis, step_id=step_id, step_order=order, status=step_status,
                            attempt=1, input_artifacts=[], output_artifacts=[], metadata_json={},
                            updated_at=last, last_heartbeat=last))
    db.commit()
    return db, engine, analysis


def _steps(db, analysis_id):
    return {s.step_id: s.status for s in db.scalars(select(WorkflowStep).where(WorkflowStep.analysis_id == analysis_id))}


def test_running_analysis_without_worker_is_requeued_from_durable_state(tmp_path):
    db, engine, analysis_id = _seed(tmp_path, AnalysisStatus.RUNNING, idle=timedelta(hours=3))
    try:
        outcome = recover_abandoned_execution(db, analysis_id, now=datetime.now(timezone.utc), stale_after=STALE)
        assert outcome["action"] == "REQUEUED"
        analysis = db.get(Analysis, analysis_id)
        dispatch = db.scalar(select(AnalysisDispatch).where(AnalysisDispatch.analysis_id == analysis_id))
        assert analysis.status == AnalysisStatus.QUEUED
        assert analysis.queue_task_id == str(dispatch.id) == outcome["dispatch_id"]
        assert dispatch.status == "PENDING" and dispatch.dispatch_generation == 1
        assert _steps(db, analysis_id) == {
            "validate_input": StepStatus.SUCCEEDED, "normalize": StepStatus.RETRYING, "annotate": StepStatus.PENDING,
        }
        events = {e.event_type for e in db.scalars(select(AuditEvent).where(AuditEvent.analysis_id == analysis_id))}
        assert {"WORKFLOW_WORKER_RECOVERY", "ANALYSIS_EXECUTION_RECOVERED"} <= events
        # A second pass finds a QUEUED analysis and does nothing.
        assert recover_abandoned_execution(db, analysis_id, now=datetime.now(timezone.utc), stale_after=STALE) is None
    finally:
        db.close(); engine.dispose()


def test_pending_cancellation_without_worker_is_finalized(tmp_path):
    db, engine, analysis_id = _seed(tmp_path, AnalysisStatus.CANCEL_REQUESTED, idle=timedelta(hours=5))
    try:
        outcome = recover_abandoned_execution(db, analysis_id, now=datetime.now(timezone.utc), stale_after=STALE)
        assert outcome["action"] == "CANCELLED"
        analysis = db.get(Analysis, analysis_id)
        assert analysis.status == AnalysisStatus.CANCELLED and analysis.completed_at is not None
        assert _steps(db, analysis_id) == {
            "validate_input": StepStatus.SUCCEEDED, "normalize": StepStatus.CANCELLED, "annotate": StepStatus.CANCELLED,
        }
        assert db.scalar(select(AnalysisDispatch).where(AnalysisDispatch.analysis_id == analysis_id)) is None
    finally:
        db.close(); engine.dispose()


def test_recent_activity_is_left_alone(tmp_path):
    # A Celery retry waiting for its countdown has no lock holder but recent activity.
    db, engine, analysis_id = _seed(tmp_path, AnalysisStatus.RUNNING, idle=timedelta(minutes=2))
    try:
        assert recover_abandoned_execution(db, analysis_id, now=datetime.now(timezone.utc), stale_after=STALE) is None
        assert db.get(Analysis, analysis_id).status == AnalysisStatus.RUNNING
        assert _steps(db, analysis_id)["normalize"] == StepStatus.RUNNING
    finally:
        db.close(); engine.dispose()


def test_terminal_analysis_is_not_touched(tmp_path):
    db, engine, analysis_id = _seed(tmp_path, AnalysisStatus.REQUIRES_REVIEW, idle=timedelta(days=1))
    try:
        assert recover_abandoned_execution(db, analysis_id, now=datetime.now(timezone.utc), stale_after=STALE) is None
    finally:
        db.close(); engine.dispose()
