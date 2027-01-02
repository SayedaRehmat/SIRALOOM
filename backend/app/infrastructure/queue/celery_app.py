from backend.app.config import settings

import hashlib

try:
    from celery import Celery
except ImportError:  # test/dev environments without queue dependencies installed
    Celery = None

ARCHIVE_SLICE_SECONDS = 300


def files_queue(toolchain_queue: str) -> str:
    """Checks of uploaded files: the same tools as the analyses, but their own places (scripts/start_worker.sh)."""
    return f"{toolchain_queue}.files"


STACK_DUMP_SIGNAL_OFFSET = 7  # kill -s $((SIGRTMIN+7)), i.e. `kill -41 <pid>` on Linux


def _enable_stack_dump_on_signal(*_args, **_kwargs) -> None:
    """`kill -41 <worker pid>` (SIGRTMIN+7) writes every thread's Python stack to the worker log.

    Support aid for a laboratory: shows what a long-running analysis is doing (which step, which query)
    without stopping it and without installing a profiler. A real-time signal is used because Celery's pool
    uses SIGUSR1 for the soft time limit, which would stop the task.
    """
    import faulthandler
    import signal

    try:
        faulthandler.register(signal.SIGRTMIN + STACK_DUMP_SIGNAL_OFFSET, all_threads=True, chain=False)
    except (AttributeError, ValueError, RuntimeError):  # not available on this platform/thread
        pass


_enable_stack_dump_on_signal()

if Celery is not None:
    from celery.signals import worker_process_init

    from backend.app.infrastructure.queue import busy_processes

    busy_processes.install()

    worker_process_init.connect(_enable_stack_dump_on_signal, weak=False)
    celery_app = Celery("siraloom", broker=settings.redis_url, backend=settings.redis_url)
    celery_app.conf.update(
        task_track_started=True,
        task_time_limit=None,
        task_acks_late=True,
        worker_prefetch_multiplier=max(1, settings.celery_worker_prefetch_multiplier),
        worker_concurrency=max(1, settings.celery_concurrency),
        worker_max_tasks_per_child=max(1, settings.celery_worker_max_tasks_per_child),
        task_reject_on_worker_lost=True,
        # Otherwise a worker that lost the queue for a second takes no other job until the running one ends (a genome: hours).
        worker_enable_prefetch_count_reduction=False,
        timezone="UTC",
        beat_schedule={
            "discover-scientific-resource-releases-daily": {
                "task": "siraloom.discover_scientific_resources",
                "schedule": 86400.0,
            },
            "advance-data-source-installs": {
                "task": "siraloom.advance_data_source_installs",
                "schedule": 10.0,
                "options": {"expires": 10},
            },
            "prepare-derived-resource-indexes": {
                "task": "siraloom.prepare_derived_resource_indexes",
                "schedule": 21600.0,
            },
            "deliver-integration-messages": {
                "task": "siraloom.deliver_integration_messages",
                "schedule": 60.0,
            },
            "check-system-readiness-daily": {
                "task": "siraloom.check_system_readiness",
                "schedule": 86400.0,
            },
            "read-canceled-licenses": {
                "task": "siraloom.check_license_online",
                "schedule": 21600.0,
            },
            "note-the-clock-for-the-license": {
                "task": "siraloom.note_clock",
                "schedule": 900.0,
                "options": {"expires": 900},
            },
            "check-resource-currency-daily": {
                "task": "siraloom.check_resource_currency",
                "schedule": 86400.0,
            },
            "compare-new-releases": {   # costs nothing while no entry waits for it; what is left over goes on at the next turn
                "task": "siraloom.compare_new_releases",
                "schedule": 300.0,
                "options": {"expires": 290.0},
            },
            "scan-reanalysis-resources-daily": {
                "task": "siraloom.scan_reanalysis_resources",
                "schedule": 86400.0,
            },
            "dispatch-pending-artifact-validation-outbox": {
                "task": "siraloom.dispatch_pending_artifact_validation_outbox",
                "schedule": 15.0,
            },
            "recover-analysis-dispatch-outbox": {
                "task": "siraloom.dispatch_pending_analysis_outbox",
                "schedule": 30.0,
            },
            "start-analyses-waiting-for-disk-space": {
                "task": "siraloom.start_waiting_analyses",
                "schedule": 120.0,
            },
            "tell-the-staff": {
                "task": "siraloom.tell_the_staff",
                "schedule": 120.0,
            },
            "erase-patient-data": {
                "task": "siraloom.erase_patient_data",
                "schedule": 120.0,
            },
            "archive-analyses": {
                "task": "siraloom.archive_analyses",
                "schedule": 3600.0,
            },
            "recover-abandoned-analysis-executions": {
                "task": "siraloom.recover_abandoned_analysis_executions",
                "schedule": 300.0,
            },
            "recover-orphaned-analysis-dispatches": {
                "task": "siraloom.recover_orphaned_analysis_dispatches",
                "schedule": 300.0,
            },
            "recover-lost-checks": {
                "task": "siraloom.recover_lost_checks",
                "schedule": 300.0,
            },
            "recover-interrupted-resource-jobs": {
                "task": "siraloom.recover_interrupted_resource_jobs",
                "schedule": 300.0,
            },
            "dispatch-pending-case-export-outbox": {
                "task": "siraloom.dispatch_pending_case_export_outbox",
                "schedule": 30.0,
            },
            "recover-orphaned-case-export-dispatches": {
                "task": "siraloom.recover_orphaned_case_export_dispatches",
                "schedule": 300.0,
            },
        },
    )

    def _finalize_transient_retry_exhaustion(
        db, analysis_id, error_message, *, task_id: str,
        error_code="ANNOTATION_PROVIDER_RETRY_EXHAUSTED", max_retries=3,
    ):
        from datetime import datetime, timezone
        from sqlalchemy import select
        from backend.app.domain.enums import AnalysisStatus, StepStatus
        from backend.app.infrastructure.audit.service import AuditService
        from backend.app.infrastructure.db.models import Analysis, AnalysisPartition, WorkflowStep

        if not isinstance(task_id, str) or not task_id.strip():
            return False
        analysis = db.get(Analysis, analysis_id, with_for_update=True)
        if analysis is None:
            return False
        # Retry exhaustion is a terminal state transition. Recheck the live
        # workflow state and dispatch generation under the row lock so a stale
        # task cannot overwrite a newer review, retry, or terminal outcome.
        if analysis.status != AnalysisStatus.RUNNING:
            return False
        if analysis.queue_task_id != task_id:
            return False

        retrying_steps = list(db.scalars(
            select(WorkflowStep).where(
                WorkflowStep.analysis_id == analysis_id,
                WorkflowStep.status == StepStatus.RETRYING,
            )
        ))
        for step in retrying_steps:
            metadata = dict(step.metadata_json or {})
            metadata["retry_exhausted"] = True
            step.status = StepStatus.FAILED
            step.error_code = error_code
            step.error_message = error_message
            step.metadata_json = metadata

        unfinished_partitions = list(db.scalars(
            select(AnalysisPartition).where(
                AnalysisPartition.analysis_id == analysis_id,
                AnalysisPartition.step_id == "annotate",
                AnalysisPartition.status.in_(("READY", "RUNNING")),
            )
        ))
        for partition in unfinished_partitions:
            partition.status = "FAILED"
            partition.lease_owner = None
            partition.lease_expires_at = None
            partition.error_code = error_code
            partition.error_message = error_message

        analysis.status = AnalysisStatus.FAILED
        analysis.completed_at = datetime.now(timezone.utc)
        AuditService(db).record(
            event_type="ANALYSIS_RETRY_EXHAUSTED",
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            actor_type="SYSTEM",
            actor_id="celery",
            reason=error_message,
            payload={"error_code": error_code, "max_retries": max_retries},
        )
        db.commit()
        return True

    def _analysis_execution_lock_key(analysis_id) -> int:
        return int.from_bytes(
            hashlib.sha256(str(analysis_id).encode("utf-8")).digest()[:8],
            byteorder="big",
            signed=True,
        )

    def _claim_analysis_execution(
        db,
        analysis_id,
        *,
        task_id: str | None = None,
        allow_running: bool = False,
        lock_connection=None,
    ) -> bool:
        """Atomically claim one persisted analysis for one Celery execution.

        The queue task ID is the durable dispatch-generation fence. A task from
        an older retry generation must not be allowed to claim an analysis that
        has since been queued with a newer dispatch intent. The pointer is
        persisted before broker publication, so this check also closes the
        publication-before-commit race.
        """
        from backend.app.domain.enums import AnalysisStatus
        from backend.app.infrastructure.db.models import Analysis
        from sqlalchemy import text

        # A worker is a system actor: the durable broker dispatch ID is its
        # authorization capability. Missing IDs must never bypass generation
        # fencing and permit direct invocation against an arbitrary analysis.
        if not isinstance(task_id, str) or not task_id.strip():
            return False

        # A PostgreSQL session-scoped advisory lock is the execution ownership
        # fence. Unlike a row lock, it remains held for the entire Celery task
        # because the claim session stays open until the task exits. If a worker
        # dies, PostgreSQL releases the lock with the connection, allowing the
        # broker-redelivered task to recover RUNNING state. A duplicate delivery
        # while the original worker is alive cannot acquire the lock and is
        # therefore fenced before it can touch workflow state.
        get_bind = getattr(db, "get_bind", None)
        bind = get_bind() if callable(get_bind) else None
        if bind is not None and bind.dialect.name == "postgresql":
            lock_key = _analysis_execution_lock_key(analysis_id)
            lock_statement = text("SELECT pg_try_advisory_lock(:lock_key)")
            lock_parameters = {"lock_key": lock_key}
            if lock_connection is not None:
                # A dedicated connection must stay checked out for the whole
                # task. Session.commit() can return its own connection to the
                # pool even while the Session object remains open.
                acquired = bool(
                    lock_connection.execute(lock_statement, lock_parameters).scalar_one()
                )
                lock_connection.commit()
            else:
                acquired = bool(db.scalar(lock_statement, lock_parameters))
            if not acquired:
                return False
            if lock_connection is not None:
                lock_connection.info["siraloom_analysis_execution_lock_key"] = lock_key

        analysis = db.get(Analysis, analysis_id, with_for_update=True)
        if analysis is None:
            return False
        if analysis.queue_task_id != task_id:
            return False
        if analysis.status == AnalysisStatus.RUNNING:
            if allow_running:
                # Release the row lock before redelivery recovery uses a second
                # session to lock and reconcile the interrupted workflow. The
                # session-scoped advisory lock remains held by this claim session.
                db.commit()
                return True
            return False
        if analysis.status not in {AnalysisStatus.CREATED, AnalysisStatus.QUEUED}:
            return False

        analysis.status = AnalysisStatus.RUNNING
        db.add(analysis)
        db.commit()
        return True

    def publish_analysis_dispatch(dispatch_id):
        """Publish one durable analysis dispatch intent.

        The dispatch row is locked so multiple relay workers cannot publish the
        same pending intent concurrently. A crash after broker publication but
        before the DB commit may cause a later duplicate publication; the
        analysis execution fence is the authoritative protection against a
        second scientific execution.
        """
        from datetime import datetime, timezone
        from backend.app.infrastructure.db.models import Analysis, AnalysisDispatch
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            dispatch = db.get(AnalysisDispatch, dispatch_id, with_for_update=True)
            if dispatch is None:
                return None
            if dispatch.status == "PUBLISHED" and dispatch.task_id:
                analysis = db.get(Analysis, dispatch.analysis_id, with_for_update=True)
                if analysis is None:
                    dispatch.status = "SUPERSEDED"
                    db.commit()
                    return None
                if str(analysis.status) != "QUEUED":
                    return dispatch.task_id
                if analysis.queue_task_id != str(dispatch.id):
                    dispatch.status = "SUPERSEDED"
                    dispatch.last_error = (
                        "Dispatch generation is no longer current for this analysis."
                    )
                    db.add(dispatch)
                    db.commit()
                    return analysis.queue_task_id
                task_state = celery_app.AsyncResult(dispatch.task_id).state
                if task_state not in {"FAILURE", "REVOKED"}:
                    return dispatch.task_id
                # The previous publication is definitively dead and the
                # analysis is still QUEUED, so this durable intent is retryable.
                # Reset the durable intent in this transaction and continue
                # with one bounded publication attempt. Do not recurse: a
                # broker that immediately reports definitive failure must not
                # turn the relay into unbounded Python recursion.
                dispatch.status = "PENDING"
                dispatch.task_id = None
                dispatch.last_error = None
                # Keep the durable generation pointer on this dispatch while
                # its broker publication is retried. Clearing it would make the
                # current dispatch look stale to the generation fence below.
                analysis.queue_task_id = str(dispatch.id)
                db.add(dispatch)
                db.add(analysis)
                db.commit()

            analysis = db.get(Analysis, dispatch.analysis_id, with_for_update=True)
            if analysis is None:
                dispatch.status = "SUPERSEDED"
                db.commit()
                return None
            if str(analysis.status) != "QUEUED":
                dispatch.status = "SUPERSEDED"
                db.commit()
                return analysis.queue_task_id

            # A retry creates a new dispatch generation and moves the durable
            # queue pointer to that generation before publication. Older
            # PENDING/PUBLISHED intents must never reclaim ownership of the
            # analysis when the outbox relay revisits them.
            if analysis.queue_task_id != str(dispatch.id):
                dispatch.status = "SUPERSEDED"
                dispatch.last_error = (
                    "Dispatch generation is no longer current for this analysis."
                )
                db.add(dispatch)
                db.commit()
                return analysis.queue_task_id

            dispatch.attempts += 1
            # Persist the current dispatch generation before broker publication.
            # A stale broker message can therefore be fenced by the worker even
            # if publication and the following DB update are not atomic.
            analysis.queue_task_id = str(dispatch.id)
            db.add(analysis)
            from backend.app.domain.analysis_queue import only_short_steps_left

            queue = str(getattr(analysis, "toolchain_queue", "bioinformatics.bcftools.1_25"))
            try:
                task = run_analysis_task.apply_async(
                    args=[str(analysis.id)],
                    task_id=str(dispatch.id),
                    queue=files_queue(queue) if only_short_steps_left(db, analysis.id) else queue,
                )
            except Exception as exc:
                dispatch.last_error = str(exc)
                db.add(dispatch)
                db.commit()
                return None

            dispatch.status = "PUBLISHED"
            dispatch.task_id = task.id
            dispatch.last_error = None
            dispatch.published_at = datetime.now(timezone.utc)
            analysis.queue_task_id = task.id
            db.add(dispatch)
            db.add(analysis)
            db.commit()
            return task.id
        finally:
            db.close()


    def publish_artifact_validation_dispatch(dispatch_id):
        """Publish one durable artifact-validation intent to its pinned toolchain queue."""
        from datetime import datetime, timedelta, timezone
        from backend.app.infrastructure.db.models import Artifact, ArtifactValidationDispatch
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            dispatch = db.get(ArtifactValidationDispatch, dispatch_id, with_for_update=True)
            if dispatch is None:
                return None
            artifact = db.get(Artifact, dispatch.artifact_id)
            if artifact is None:
                dispatch.status = "FAILED"
                dispatch.last_error = "Artifact row is missing; validation cannot execute."
                db.commit()
                return None
            if artifact.validation_status != "PENDING":
                dispatch.status = "COMPLETED"
                dispatch.completed_at = datetime.now(timezone.utc)
                db.commit()
                return None
            if dispatch.status in {"COMPLETED", "FAILED", "RUNNING", "RETRYING"}:
                return None

            now = datetime.now(timezone.utc)
            if dispatch.status == "PUBLISHED" and dispatch.task_id:
                state = celery_app.AsyncResult(dispatch.task_id).state
                if state in {"FAILURE", "REVOKED"}:
                    dispatch.status = "PENDING"
                    dispatch.task_id = None
                    dispatch.last_error = f"Previous broker task ended in {state}; preparing a new publication."
                elif state == "PENDING":
                    published_at = dispatch.published_at
                    if published_at is not None and published_at.tzinfo is None:
                        published_at = published_at.replace(tzinfo=timezone.utc)
                    if published_at is not None and now - published_at < timedelta(minutes=3):
                        return dispatch.task_id
                    # A PENDING broker state is ambiguous, not proof of loss.
                    # Republish only after a conservative stale window, using the
                    # same deterministic task ID so worker-side fencing remains
                    # authoritative if the original delivery was merely delayed.
                    task_id = dispatch.task_id
                    task = run_artifact_validation_task.apply_async(
                        args=[str(dispatch.artifact_id)],
                        task_id=task_id,
                        queue=files_queue(dispatch.toolchain_queue),
                    )
                    dispatch.published_at = now
                    dispatch.attempts += 1
                    dispatch.last_error = None
                    db.add(dispatch)
                    db.commit()
                    return task.id
                else:
                    return dispatch.task_id

            # Persist the generation/task identity before broker publication.
            # If the relay dies after this commit, the stale-PENDING recovery
            # above republishes the same ID. A fast worker can never observe a
            # missing or uncommitted dispatch generation.
            dispatch.status = "PUBLISHED"
            dispatch.task_id = str(dispatch.id)
            dispatch.published_at = now
            dispatch.attempts += 1
            dispatch.last_error = None
            db.add(dispatch)
            db.commit()

            try:
                task = run_artifact_validation_task.apply_async(
                    args=[str(dispatch.artifact_id)],
                    task_id=str(dispatch.id),
                    queue=files_queue(dispatch.toolchain_queue),
                )
            except Exception as exc:
                dispatch.status = "PENDING"
                dispatch.task_id = None
                dispatch.last_error = str(exc)[:4000]
                db.add(dispatch)
                db.commit()
                return None
            return task.id
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()


    @celery_app.task(name="siraloom.dispatch_pending_artifact_validation_outbox", autoretry_for=(), acks_late=True)
    def dispatch_pending_artifact_validation_outbox():
        from sqlalchemy import select
        from backend.app.infrastructure.db.models import ArtifactValidationDispatch
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            dispatch_ids = list(db.scalars(
                select(ArtifactValidationDispatch.id).where(
                    ArtifactValidationDispatch.status.in_(("PENDING", "PUBLISHED"))
                ).order_by(ArtifactValidationDispatch.created_at)
            ))
        finally:
            db.close()

        dispatched = 0
        for dispatch_id in dispatch_ids:
            if publish_artifact_validation_dispatch(dispatch_id):
                dispatched += 1
        return {"inspected": len(dispatch_ids), "dispatched": dispatched}


    @celery_app.task(bind=True, name="siraloom.run_artifact_validation", autoretry_for=(), acks_late=True, max_retries=3)
    def run_artifact_validation_task(self, artifact_id: str):
        from datetime import datetime, timezone
        from uuid import UUID
        from celery.exceptions import Reject
        from sqlalchemy import select
        from backend.app.config import settings
        from backend.app.infrastructure.db.models import Artifact, ArtifactValidationDispatch, Case
        from backend.app.infrastructure.db.session import SessionLocal
        from backend.app.domain.artifact_validation import validate_persisted_artifact
        from backend.app.domain.ingestion import VCFValidationUnavailable

        artifact_uuid = UUID(artifact_id)
        task_id = str(self.request.id or "")
        redelivered = bool((self.request.delivery_info or {}).get("redelivered"))
        db = SessionLocal()
        try:
            dispatch = db.scalar(
                select(ArtifactValidationDispatch)
                .where(ArtifactValidationDispatch.artifact_id == artifact_uuid)
                .with_for_update()
            )
            if dispatch is None:
                return {"artifact_id": artifact_id, "status": "DISPATCH_NOT_FOUND"}
            if dispatch.task_id != task_id:
                return {"artifact_id": artifact_id, "status": "STALE_TASK_FENCED"}
            if dispatch.status in {"COMPLETED", "FAILED"}:
                return {"artifact_id": artifact_id, "status": dispatch.status}
            if dispatch.status == "RUNNING" and not redelivered and self.request.retries == 0:
                return {"artifact_id": artifact_id, "status": "ALREADY_CLAIMED"}

            artifact = db.get(Artifact, artifact_uuid)
            case = db.get(Case, artifact.case_id) if artifact is not None else None
            if (
                artifact is None
                or case is None
                or dispatch.artifact_id != artifact.id
                or dispatch.case_id != artifact.case_id
                or dispatch.organization_id != case.organization_id
            ):
                dispatch.status = "FAILED"
                dispatch.last_error = "Validation dispatch tenant/case/artifact identity does not match persisted records."
                dispatch.completed_at = datetime.now(timezone.utc)
                db.add(dispatch)
                db.commit()
                return {"artifact_id": artifact_id, "status": "IDENTITY_MISMATCH"}

            if (
                dispatch.toolchain_profile_id != settings.bcftools_profile_id
                or dispatch.toolchain_bcftools_version != settings.bcftools_version
                or dispatch.toolchain_htslib_version != settings.htslib_version
            ):
                raise Reject(
                    "Artifact validation task reached a worker with a different BCFtools/HTSlib profile.",
                    requeue=True,
                )
            if redelivered and dispatch.attempts >= 10:      # a file that ends the worker each time (memory) must not do so for ever
                dispatch.status = "FAILED"
                dispatch.last_error = "The worker stopped again and again during this check. Look at its memory and disk space."
                dispatch.completed_at = datetime.now(timezone.utc)
                db.commit()
                return {"artifact_id": artifact_id, "status": "FAILED"}
            dispatch.status = "RUNNING"
            dispatch.attempts += 1
            dispatch.started_at = datetime.now(timezone.utc)
            dispatch.last_error = None
            db.add(dispatch)
            db.commit()
        finally:
            db.close()

        try:
            result = validate_persisted_artifact(artifact_uuid)
        except VCFValidationUnavailable as exc:
            retry_db = SessionLocal()
            try:
                dispatch = retry_db.scalar(
                    select(ArtifactValidationDispatch)
                    .where(ArtifactValidationDispatch.artifact_id == artifact_uuid)
                    .with_for_update()
                )
                if dispatch is not None and dispatch.task_id == task_id:
                    dispatch.status = "RETRYING"
                    dispatch.last_error = str(exc)[:4000]
                    retry_db.add(dispatch)
                    retry_db.commit()
            finally:
                retry_db.close()
            if self.request.retries >= 3:
                terminal_db = SessionLocal()
                try:
                    dispatch = terminal_db.scalar(
                        select(ArtifactValidationDispatch)
                        .where(ArtifactValidationDispatch.artifact_id == artifact_uuid)
                        .with_for_update()
                    )
                    if dispatch is not None and dispatch.task_id == task_id:
                        dispatch.status = "FAILED"
                        dispatch.last_error = f"Validation unavailable after bounded retries: {exc}"[:4000]
                        dispatch.completed_at = datetime.now(timezone.utc)
                        terminal_db.add(dispatch)
                        terminal_db.commit()
                finally:
                    terminal_db.close()
                raise
            raise self.retry(exc=exc, countdown=min(60, 5 * (2 ** self.request.retries)), max_retries=3)
        except Exception as exc:
            failure_db = SessionLocal()
            try:
                dispatch = failure_db.scalar(
                    select(ArtifactValidationDispatch)
                    .where(ArtifactValidationDispatch.artifact_id == artifact_uuid)
                    .with_for_update()
                )
                if dispatch is not None and dispatch.task_id == task_id:
                    dispatch.status = "FAILED"
                    dispatch.last_error = str(exc)[:4000]
                    dispatch.completed_at = datetime.now(timezone.utc)
                    failure_db.add(dispatch)
                    failure_db.commit()
            finally:
                failure_db.close()
            raise

        complete_db = SessionLocal()
        try:
            dispatch = complete_db.scalar(
                select(ArtifactValidationDispatch)
                .where(ArtifactValidationDispatch.artifact_id == artifact_uuid)
                .with_for_update()
            )
            if dispatch is not None and dispatch.task_id == task_id:
                dispatch.status = "COMPLETED"
                dispatch.completed_at = datetime.now(timezone.utc)
                dispatch.last_error = None
                complete_db.add(dispatch)
                complete_db.commit()
        finally:
            complete_db.close()
        return result


    def _hand_over_next_analyses() -> None:
        """Called when an analysis starts or ends; a failure is repaired by the periodic relay."""
        from backend.app.domain.analysis_queue import next_dispatches
        from backend.app.infrastructure.db.session import SessionLocal

        try:
            with SessionLocal() as db:
                dispatch_ids = next_dispatches(db)
            for dispatch_id in dispatch_ids:
                publish_analysis_dispatch(dispatch_id)
        except Exception:
            import logging

            logging.getLogger(__name__).warning("The next analysis could not be handed over now", exc_info=True)

    def _is_the_turn_of(analysis_id: str, task_id: str | None) -> bool:
        """The analysis waits for exactly this message."""
        from uuid import UUID

        from backend.app.infrastructure.db.models import Analysis
        from backend.app.infrastructure.db.session import SessionLocal

        with SessionLocal() as db:
            analysis = db.get(Analysis, UUID(analysis_id))
            return analysis is not None and str(analysis.status) == "QUEUED" and bool(task_id) and analysis.queue_task_id == task_id

    @celery_app.task(bind=True, autoretry_for=(), acks_late=True, max_retries=3)
    def run_analysis_task(self, analysis_id: str):
        """One execution of an analysis; it waits for a database that went away and goes on from the last saved part."""
        import logging
        import time
        from uuid import UUID

        from celery.exceptions import Reject, Retry

        from backend.app.infrastructure.db.connection_loss import (
            MAX_LOSSES, DatabaseConnectionLost, database_was_lost, wait_for_database,
        )
        from backend.app.infrastructure.db.session import SessionLocal, engine

        losses, give_back = 0, time.monotonic() + 900
        while True:
            try:
                result = _run_analysis_once(self, analysis_id, after_database_loss=losses > 0)
                if result.get("status") != "ALREADY_CLAIMED_OR_TERMINAL" or not _is_the_turn_of(analysis_id, self.request.id):
                    return result
                # Signed (or continued) in the seconds in which the part before was still finishing: it holds the analysis, and
                # this is the only message for the next part. Dropped, the case stayed "queued" for ever.
                if time.monotonic() > give_back:
                    raise Reject("The part before is still running", requeue=True)
                time.sleep(2)
            except (Exception, DatabaseConnectionLost) as exc:
                if not database_was_lost(exc) or isinstance(exc, (Retry, Reject)):
                    raise
                losses += 1
                logging.getLogger(__name__).warning("The database went away while analysis %s was running (%d)", analysis_id, losses)
                if not wait_for_database(engine):
                    raise RuntimeError("The database did not come back; the analysis is resumed by the recovery task.") from exc
                if losses >= MAX_LOSSES:
                    terminal_db = SessionLocal()
                    try:
                        from backend.app.workflows.variant import recover_interrupted_execution

                        recover_interrupted_execution(terminal_db, UUID(analysis_id))
                        _finalize_transient_retry_exhaustion(
                            terminal_db, UUID(analysis_id),
                            f"The database connection was lost {losses} times during this analysis. {exc}"[:2000],
                            error_code="DATABASE_CONNECTION_LOST", max_retries=losses, task_id=self.request.id,
                        )
                    finally:
                        terminal_db.close()
                    raise RuntimeError("The database connection was lost too often.") from exc

    def _run_analysis_once(self, analysis_id: str, *, after_database_loss: bool):
        import time
        from uuid import UUID
        from backend.app.workflows.variant import (
            recover_interrupted_execution,
            run_variant_analysis,
            TransientWorkflowError,
        )
        from backend.app.infrastructure.db.session import SessionLocal, engine

        redelivered = bool((self.request.delivery_info or {}).get("redelivered"))
        is_retry = self.request.retries > 0
        # Hold the PostgreSQL session-level advisory lock on a dedicated
        # checked-out connection. Session.commit() releases a Session's
        # connection to the pool; keeping only the Session object alive is not
        # sufficient to preserve lock ownership across workflow commits.
        claim_lock_connection = (
            engine.connect() if engine.dialect.name == "postgresql" else None
        )
        claim_db = SessionLocal()
        keeper = None
        try:
            claim_options = (
                {"lock_connection": claim_lock_connection}
                if claim_lock_connection is not None
                else {}
            )
            from backend.app.infrastructure.db.models import Analysis
            from backend.app.domain.toolchain_profiles import ToolchainProfileError, assert_analysis_toolchain_matches_worker
            persisted_analysis = claim_db.get(Analysis, UUID(analysis_id))
            if persisted_analysis is None:
                return {"analysis_id": analysis_id, "status": "NOT_FOUND"}
            try:
                assert_analysis_toolchain_matches_worker(
                    persisted_analysis,
                    worker_profile_id=settings.bcftools_profile_id,
                    worker_bcftools_version=settings.bcftools_version,
                    worker_htslib_version=settings.htslib_version,
                )
            except ToolchainProfileError as exc:
                from celery.exceptions import Reject
                # A wrong pool must not fail/ack a task assigned to another
                # native toolchain. Requeue the same broker message so the
                # correctly configured profile pool can claim it later.
                raise Reject(str(exc), requeue=True) from exc
            claimed = _claim_analysis_execution(
                claim_db,
                UUID(analysis_id),
                task_id=self.request.id,
                allow_running=redelivered or is_retry or after_database_loss,
                **claim_options,
            )
            if not claimed:
                return {"analysis_id": analysis_id, "status": "ALREADY_CLAIMED_OR_TERMINAL"}
            if claim_lock_connection is not None:
                from backend.app.infrastructure.db.execution_lock import ExecutionLockKeeper

                keeper = ExecutionLockKeeper(
                    engine, claim_lock_connection, _analysis_execution_lock_key(UUID(analysis_id))).start()
            _hand_over_next_analyses()

            if redelivered or after_database_loss:
                recovery_db = SessionLocal()
                try:
                    recover_interrupted_execution(recovery_db, UUID(analysis_id))
                finally:
                    recovery_db.close()
            try:
                started = time.monotonic()
                run_variant_analysis(UUID(analysis_id))
                if time.monotonic() - started > 30:          # not after a short step such as a signature
                    from backend.app.infrastructure.db.warm import refresh_statistics

                    refresh_statistics(claim_db)
            except TransientWorkflowError as exc:
                if self.request.retries >= exc.max_retries:
                    terminal_db = SessionLocal()
                    try:
                        _finalize_transient_retry_exhaustion(
                            terminal_db,
                            UUID(analysis_id),
                            str(exc),
                            error_code=exc.error_code,
                            max_retries=exc.max_retries,
                            task_id=self.request.id,
                        )
                    finally:
                        terminal_db.close()
                    raise
                raise self.retry(
                    exc=exc,
                    countdown=exc.countdown,
                    max_retries=exc.max_retries,
                )
            from backend.app.infrastructure.db.models import Analysis
            analysis = claim_db.get(Analysis, UUID(analysis_id))
            if analysis is not None:
                # SessionLocal uses expire_on_commit=False. The workflow runs in
                # another session and may have completed/review-blocked the analysis;
                # refresh before returning or the task result can report stale RUNNING.
                refresh = getattr(claim_db, "refresh", None)
                if callable(refresh):
                    refresh(analysis)
            _start_case_followups(analysis_id)
            return {"analysis_id": analysis_id, "status": str(analysis.status) if analysis else "NOT_FOUND"}
        finally:
            if keeper is not None:
                claim_lock_connection = keeper.stop()
            claim_db.close()
            if claim_lock_connection is not None:
                try:
                    lock_key = claim_lock_connection.info.pop(
                        "siraloom_analysis_execution_lock_key", None
                    )
                except Exception:  # the connection is closed: PostgreSQL has released its locks
                    lock_key = None
                try:
                    if lock_key is not None:
                        from sqlalchemy import text

                        claim_lock_connection.execute(
                            text("SELECT pg_advisory_unlock(:lock_key)"),
                            {"lock_key": lock_key},
                        ).scalar_one()
                        claim_lock_connection.commit()
                except Exception:
                    # A broken connection already causes PostgreSQL to release
                    # its session locks when it detects disconnect. Do not mask
                    # the scientific workflow's result with unlock cleanup.
                    claim_lock_connection.invalidate()
                finally:
                    claim_lock_connection.close()


    def _case_export_execution_lock_key(export_id) -> int:
        return int.from_bytes(
            hashlib.sha256(str(export_id).encode("utf-8")).digest()[:8],
            byteorder="big",
            signed=True,
        )


    def _claim_case_export_execution(
        db,
        export_id,
        *,
        task_id: str | None = None,
        allow_running: bool = False,
        lock_connection=None,
    ) -> bool:
        from backend.app.infrastructure.db.models import CaseExport
        from sqlalchemy import text

        # The durable dispatch ID is the worker's execution capability.
        if not isinstance(task_id, str) or not task_id.strip():
            return False

        get_bind = getattr(db, "get_bind", None)
        bind = get_bind() if callable(get_bind) else None
        if bind is not None and bind.dialect.name == "postgresql":
            lock_key = _case_export_execution_lock_key(export_id)
            lock_statement = text("SELECT pg_try_advisory_lock(:lock_key)")
            lock_parameters = {"lock_key": lock_key}
            if lock_connection is not None:
                # Never acquire this lock through the ORM Session when the task
                # commits: that connection may be returned to the pool mid-task.
                acquired = bool(
                    lock_connection.execute(
                        lock_statement, lock_parameters
                    ).scalar_one()
                )
                lock_connection.commit()
            else:
                acquired = bool(db.scalar(lock_statement, lock_parameters))
            if not acquired:
                return False
            if lock_connection is not None:
                lock_connection.info[
                    "siraloom_case_export_execution_lock_key"
                ] = lock_key

        export = db.get(CaseExport, export_id, with_for_update=True)
        if export is None:
            return False
        if export.queue_task_id != task_id:
            return False
        if export.status == "RUNNING":
            if allow_running:
                db.commit()
                return True
            return False
        if export.status != "QUEUED":
            return False
        export.status = "RUNNING"
        db.add(export)
        db.commit()
        return True

    def publish_case_export_dispatch(dispatch_id):
        from datetime import datetime, timezone
        from backend.app.infrastructure.db.models import CaseExport, CaseExportDispatch
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            dispatch = db.get(CaseExportDispatch, dispatch_id, with_for_update=True)
            if dispatch is None:
                return None
            export = db.get(CaseExport, dispatch.case_export_id, with_for_update=True)
            if export is None:
                dispatch.status = "SUPERSEDED"
                db.commit()
                return None

            if dispatch.status == "PUBLISHED" and dispatch.task_id:
                if export.status != "QUEUED" or export.queue_task_id != str(dispatch.id):
                    dispatch.status = "SUPERSEDED"
                    db.add(dispatch)
                    db.commit()
                    return export.queue_task_id
                task_state = celery_app.AsyncResult(dispatch.task_id).state
                if task_state not in {"FAILURE", "REVOKED"}:
                    return dispatch.task_id
                dispatch.status = "PENDING"
                dispatch.task_id = None
                dispatch.last_error = None
                export.queue_task_id = str(dispatch.id)
                db.add(dispatch)
                db.add(export)
                db.commit()

            if export.status != "QUEUED" or export.queue_task_id != str(dispatch.id):
                dispatch.status = "SUPERSEDED"
                db.add(dispatch)
                db.commit()
                return export.queue_task_id

            dispatch.attempts += 1
            export.queue_task_id = str(dispatch.id)
            db.add(export)
            try:
                task = run_case_export_task.apply_async(
                    args=[str(export.id)],
                    task_id=str(dispatch.id),
                )
            except Exception as exc:
                dispatch.last_error = str(exc)
                db.add(dispatch)
                db.commit()
                return None

            dispatch.status = "PUBLISHED"
            dispatch.task_id = task.id
            dispatch.last_error = None
            dispatch.published_at = datetime.now(timezone.utc)
            export.queue_task_id = task.id
            db.add(dispatch)
            db.add(export)
            db.commit()
            return task.id
        finally:
            db.close()


    @celery_app.task(name="siraloom.dispatch_pending_case_export_outbox", autoretry_for=(), acks_late=True)
    def dispatch_pending_case_export_outbox():
        from sqlalchemy import select
        from backend.app.infrastructure.db.models import CaseExport, CaseExportDispatch
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            pending_ids = list(db.scalars(
                select(CaseExportDispatch.id)
                .join(CaseExport, CaseExport.id == CaseExportDispatch.case_export_id)
                .where(
                    CaseExport.status == "QUEUED",
                    CaseExportDispatch.status.in_(("PENDING", "PUBLISHED")),
                )
            ))
        finally:
            db.close()

        dispatched = 0
        for dispatch_id in pending_ids:
            if publish_case_export_dispatch(dispatch_id):
                dispatched += 1
        return {"inspected": len(pending_ids), "dispatched": dispatched}


    @celery_app.task(name="siraloom.recover_orphaned_case_export_dispatches", autoretry_for=(), acks_late=True)
    def recover_orphaned_case_export_dispatches():
        from datetime import UTC, datetime
        from uuid import uuid4

        from sqlalchemy import func, select, text

        from backend.app.infrastructure.audit.service import AuditService
        from backend.app.infrastructure.db.models import CaseExport, CaseExportDispatch
        from backend.app.infrastructure.db.session import SessionLocal, engine

        db = SessionLocal()
        inspected = 0
        recovered = 0
        max_dispatch_generations = 4
        try:
            export_ids = list(db.scalars(
                select(CaseExport.id).where(
                    CaseExport.status == "QUEUED",
                    CaseExport.queue_task_id.is_(None),
                )
            ))
            for export_id in export_ids:
                export = db.get(CaseExport, export_id, with_for_update=True)
                if export is None or export.status != "QUEUED" or export.queue_task_id is not None:
                    continue
                inspected += 1
                generation = (
                    db.scalar(
                        select(func.coalesce(func.max(CaseExportDispatch.dispatch_generation), 0))
                        .where(CaseExportDispatch.case_export_id == export.id)
                    )
                    or 0
                ) + 1
                dispatch = CaseExportDispatch(
                    id=uuid4(),
                    case_export_id=export.id,
                    dispatch_generation=generation,
                    status="PENDING",
                    task_id=None,
                    attempts=0,
                )
                export.queue_task_id = str(dispatch.id)
                db.add(dispatch)
                db.add(export)
                AuditService(db).record(
                    event_type="CASE_EXPORT_DISPATCH_RECOVERED",
                    case_id=export.case_id,
                    analysis_id=None,
                    actor_type="SYSTEM",
                    actor_id="case-export-recovery",
                    operation="RECOVER_QUEUED_EXPORT",
                    payload={
                        "replacement_dispatch_id": str(dispatch.id),
                        "dispatch_generation": generation,
                        "recovery_mode": "LEGACY_TO_DURABLE_OUTBOX",
                    },
                )
                db.commit()
                if publish_case_export_dispatch(dispatch.id):
                    recovered += 1

            # A task that failed while its DB was unavailable can leave the
            # export RUNNING because its failure state/audit transaction could
            # not be committed. Recover only when the current persisted task is
            # definitively dead; PENDING/STARTED/unknown broker states are not
            # evidence that the task is absent.
            running_ids = list(db.scalars(
                select(CaseExport.id).where(
                    CaseExport.status == "RUNNING",
                    CaseExport.queue_task_id.is_not(None),
                )
            ))
            for export_id in running_ids:
                current_task_id = db.scalar(
                    select(CaseExport.queue_task_id).where(CaseExport.id == export_id)
                )
                if not current_task_id:
                    continue
                current_task_id = str(current_task_id)
                dispatch_snapshot = db.scalar(
                    select(CaseExportDispatch).where(
                        CaseExportDispatch.case_export_id == export_id,
                        CaseExportDispatch.task_id == current_task_id,
                        CaseExportDispatch.status == "PUBLISHED",
                    )
                )
                if dispatch_snapshot is None:
                    continue

                inspected += 1
                task_state = celery_app.AsyncResult(current_task_id).state
                if task_state == "SUCCESS":
                    # A successful broker result with a nonterminal database
                    # export is inconsistent, but it is not proof of worker
                    # loss. Keep it visible for reconciliation instead of
                    # automatically creating another export.
                    continue
                lock_connection = None
                lock_key = None
                execution_lock_acquired = False
                if engine.dialect.name == "postgresql":
                    # The worker holds this session-level lock for its entire
                    # export. It provides durable liveness evidence even when
                    # the Celery result has expired or the result backend is
                    # unavailable. Keep it until the replacement generation is
                    # committed so a redelivery cannot claim the stale task in
                    # the recovery/commit race.
                    lock_connection = engine.connect()
                    lock_key = _case_export_execution_lock_key(export_id)
                    try:
                        execution_lock_acquired = bool(
                            lock_connection.execute(
                                text("SELECT pg_try_advisory_lock(:lock_key)"),
                                {"lock_key": lock_key},
                            ).scalar_one()
                        )
                        lock_connection.commit()
                    except Exception:
                        lock_connection.invalidate()
                        lock_connection.close()
                        raise
                    if not execution_lock_acquired:
                        lock_connection.close()
                        continue
                elif task_state not in {"FAILURE", "REVOKED"}:
                    # SQLite and other non-PostgreSQL deployments have no
                    # equivalent cross-process worker lock; retain the
                    # conservative terminal-result-only recovery behavior.
                    continue

                replacement_id = None
                try:
                    export = db.get(CaseExport, export_id, with_for_update=True)
                    if (
                        export is None
                        or export.status != "RUNNING"
                        or str(export.queue_task_id or "") != current_task_id
                    ):
                        continue
                    dispatch = db.scalar(
                        select(CaseExportDispatch)
                        .where(
                            CaseExportDispatch.case_export_id == export.id,
                            CaseExportDispatch.task_id == current_task_id,
                            CaseExportDispatch.status == "PUBLISHED",
                        )
                        .with_for_update()
                    )
                    if dispatch is None:
                        continue

                    if dispatch.dispatch_generation >= max_dispatch_generations:
                        dispatch.status = "FAILED"
                        dispatch.last_error = "Case export task retries were exhausted."
                        export.status = "FAILED"
                        export.error_code = "CASE_EXPORT_RETRY_EXHAUSTED"
                        export.error_message = (
                            "Case export failed after the configured number of attempts. "
                            "Contact a laboratory administrator."
                        )
                        export.completed_at = datetime.now(UTC)
                        db.add(dispatch)
                        db.add(export)
                        AuditService(db).record(
                            event_type="CASE_EXPORT_FAILED",
                            case_id=export.case_id,
                            analysis_id=None,
                            actor_type="SYSTEM",
                            actor_id="case-export-recovery",
                            subject_type="CASE_EXPORT",
                            subject_id=str(export.id),
                            operation="RETRY_EXHAUSTED",
                            reason="Case export task retries were exhausted.",
                            payload={
                                "last_task_id": current_task_id,
                                "celery_state": task_state,
                                "dispatch_generation": dispatch.dispatch_generation,
                            },
                        )
                        db.commit()
                        continue

                    generation = (
                        db.scalar(
                            select(func.coalesce(func.max(CaseExportDispatch.dispatch_generation), 0))
                            .where(CaseExportDispatch.case_export_id == export.id)
                        )
                        or 0
                    ) + 1
                    replacement = CaseExportDispatch(
                        id=uuid4(),
                        case_export_id=export.id,
                        dispatch_generation=generation,
                        status="PENDING",
                        task_id=None,
                        attempts=0,
                    )
                    dispatch.status = "SUPERSEDED"
                    dispatch.last_error = (
                        "Execution lock was unheld after dispatch."
                        if execution_lock_acquired and task_state not in {"FAILURE", "REVOKED"}
                        else "Celery reported the prior task as failed or revoked."
                    )
                    export.status = "QUEUED"
                    export.queue_task_id = str(replacement.id)
                    export.completed_at = None
                    export.error_code = None
                    export.error_message = None
                    db.add_all([dispatch, replacement, export])
                    AuditService(db).record(
                        event_type="CASE_EXPORT_DISPATCH_RECOVERED",
                        case_id=export.case_id,
                        analysis_id=None,
                        actor_type="SYSTEM",
                        actor_id="case-export-recovery",
                        operation="RECOVER_FAILED_EXPORT_TASK",
                        payload={
                            "previous_task_id": current_task_id,
                            "replacement_dispatch_id": str(replacement.id),
                            "dispatch_generation": generation,
                            "celery_state": task_state,
                            "recovery_reason": (
                                "EXECUTION_LOCK_UNHELD"
                                if execution_lock_acquired and task_state not in {"FAILURE", "REVOKED"}
                                else "CELERY_TERMINAL_FAILURE"
                            ),
                        },
                    )
                    db.commit()
                    replacement_id = replacement.id
                finally:
                    if lock_connection is not None:
                        try:
                            lock_connection.execute(
                                text("SELECT pg_advisory_unlock(:lock_key)"),
                                {"lock_key": lock_key},
                            ).scalar_one()
                            lock_connection.commit()
                        except Exception:
                            lock_connection.invalidate()
                        finally:
                            lock_connection.close()

                if replacement_id is not None and publish_case_export_dispatch(replacement_id):
                    recovered += 1
            return {"inspected": inspected, "recovered": recovered}
        finally:
            db.close()


    @celery_app.task(name="siraloom.scan_reanalysis_resources", autoretry_for=(), acks_late=True)
    def scan_reanalysis_resources(organization_id: str | None = None):
        from uuid import UUID
        from backend.app.domain.reanalysis import scan_active_resources_for_reanalysis
        from backend.app.infrastructure.db.session import SessionLocal

        scoped_organization_id = UUID(organization_id) if organization_id else None
        db = SessionLocal()
        try:
            candidates_created = scan_active_resources_for_reanalysis(
                db, organization_id=scoped_organization_id
            )
            return {"candidates_created": candidates_created}
        finally:
            db.close()

    @celery_app.task(name="siraloom.compare_new_releases", autoretry_for=(), acks_late=True)
    def compare_new_releases_task():
        """Which waiting cases a new release really concerns; in portions, so that patient analyses get their turn."""
        import redis as redis_lib

        from backend.app.domain.reanalysis import compare_new_releases
        from backend.app.infrastructure.db.session import SessionLocal

        lock = redis_lib.Redis.from_url(settings.redis_url).lock("siraloom:compare-new-releases", timeout=3000, blocking=False)
        if not lock.acquire(blocking=False):
            return {"skipped": "another worker compares the new releases"}
        db = SessionLocal()
        try:
            finished = compare_new_releases(db)
        finally:
            db.close()
            try:
                lock.release()
            except redis_lib.exceptions.LockError:   # it took longer than the lock lasts
                pass
        return {"finished": finished}

    @celery_app.task(name="siraloom.discover_scientific_resources", autoretry_for=(), acks_late=True)
    def discover_scientific_resources():
        from backend.app.domain.resource_discovery import discover_resource_candidates
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            return discover_resource_candidates(db)
        finally:
            db.close()

    @celery_app.task(name="siraloom.dispatch_pending_analysis_outbox", autoretry_for=(), acks_late=True)
    def dispatch_pending_analysis_outbox():
        """Relay durable analysis dispatch intents to Celery."""
        from sqlalchemy import select
        from backend.app.domain.enums import AnalysisStatus
        from backend.app.infrastructure.db.models import Analysis, AnalysisDispatch
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            # Only analyses that are currently QUEUED have an active broker
            # execution intent. A retry moves the analysis back to QUEUED before
            # creating its new generation, so this remains safe for retries while
            # preventing the periodic relay from repeatedly touching historical
            # dispatches after an analysis reaches RUNNING or a terminal state.
            pending_ids = list(db.scalars(
                select(AnalysisDispatch.id)
                .join(Analysis, Analysis.id == AnalysisDispatch.analysis_id)
                .where(
                    Analysis.status == AnalysisStatus.QUEUED,
                    AnalysisDispatch.status == "PUBLISHED",
                )
            ))
            from backend.app.domain.analysis_queue import next_dispatches

            pending_ids.extend(next_dispatches(db))
        finally:
            db.close()

        dispatched = 0
        for dispatch_id in pending_ids:
            if publish_analysis_dispatch(dispatch_id):
                dispatched += 1
        return {"inspected": len(pending_ids), "dispatched": dispatched}


    @celery_app.task(name="siraloom.prepare_derived_resource_indexes", autoretry_for=(), acks_late=True)
    def prepare_derived_resource_indexes():
        """Rebuild derived query indexes of active resources whose index is missing or from an older schema.

        After an upgrade that changes a derived index format (for example the ClinVar index), active
        resources are re-indexed here, outside patient analyses, instead of during the first
        analysis's evidence step. Already-current indexes are confirmed without rebuilding.
        """
        from pathlib import Path

        from sqlalchemy import select

        from backend.app.adapters.evidence.clinvar import ClinVarProviderError, build_release_index
        from backend.app.domain.artifact_build import active_reference
        from backend.app.infrastructure.audit.service import AuditService
        from backend.app.infrastructure.db.models import Resource
        from backend.app.infrastructure.db.session import SessionLocal

        import redis as redis_lib

        # One build at a time across all workers: a full ClinVar index is hours of CPU and about 12 GB.
        lock = redis_lib.Redis.from_url(settings.redis_url).lock("siraloom:derived-index-build", timeout=6 * 3600,
                                                                  blocking=False)
        if not lock.acquire(blocking=False):
            return {"skipped": "another worker is preparing derived indexes"}
        db = SessionLocal()
        prepared = []
        try:
            for resource in db.scalars(select(Resource).where(
                Resource.status == "ACTIVE", Resource.provider == "NCBI ClinVar")).all():
                path = Path(str(resource.location or ""))
                if not path.is_file():
                    continue
                works_with_37 = active_reference(db, resource.organization_id, "GRCh37") is not None
                for build in ([resource.genome_build] if resource.genome_build
                              else ["GRCh38", "GRCh37"] if works_with_37 else ["GRCh38"]):
                    try:
                        result = build_release_index(xml_path=path, resource_id=resource.id,
                                                     resource_version=resource.version, genome_build=build,
                                                     index_root=settings.resource_cache_root)
                    except (ClinVarProviderError, OSError) as exc:
                        result = {"error": str(exc)[:500]}
                    prepared.append({"resource_id": str(resource.id), "build": build,
                                     **{k: result.get(k) for k in ("reused_existing_index", "distinct_variants", "error")}})
                    if not result.get("reused_existing_index"):
                        AuditService(db).record(
                            event_type="RESOURCE_DERIVED_INDEX_PREPARED", case_id=None, analysis_id=None,
                            actor_type="SYSTEM", actor_id="resource-maintenance", subject_type="RESOURCE",
                            subject_id=str(resource.id), operation="INDEX", reason="Derived index missing or outdated",
                            payload=prepared[-1])
                        db.commit()
            return {"prepared": prepared}
        finally:
            db.close()
            try:
                lock.release()
            except Exception:  # expired or already released
                pass

    from celery.signals import worker_ready

    @worker_ready.connect
    def _prepare_indexes_after_start(sender=None, **_kwargs):
        """After an install or upgrade, rebuild outdated derived indexes now rather than at the next 6-hour run
        or inside the first patient's analysis."""
        try:
            celery_app.send_task("siraloom.prepare_derived_resource_indexes", countdown=30)
        except Exception:  # broker not reachable yet: the periodic schedule still covers it
            pass

    @worker_ready.connect
    def _continue_interrupted_analyses_after_start(sender=None, **_kwargs):
        """A worker that starts after a stop, crash or power loss continues the interrupted analyses after a minute.

        The execution lock proves that no other worker has them. Without this they waited 15 to 20 minutes.
        """
        try:
            celery_app.send_task("siraloom.recover_abandoned_analysis_executions", kwargs={"idle_minutes": 1}, countdown=75)
            celery_app.send_task("siraloom.recover_lost_checks", kwargs={"idle_minutes": 1}, countdown=75)
        except Exception:  # broker not reachable yet: the periodic schedule still covers it
            pass

    @celery_app.task(name="siraloom.worker_readiness", autoretry_for=(), acks_late=False)
    def worker_readiness(resource_ids):
        """Readiness checks that must run where analyses run (tools in the worker image, mounted data)."""
        from backend.app.domain.system_readiness import worker_side_checks

        return worker_side_checks(list(resource_ids or []))

    @celery_app.task(name="siraloom.check_system_readiness", autoretry_for=(), acks_late=True)
    def check_system_readiness():
        """Run the laboratory readiness check and notify stewards of anything that would stop an analysis."""
        from backend.app.domain.system_readiness import notify_readiness_failures
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            return {"notifications": notify_readiness_failures(db)}
        finally:
            db.close()

    @celery_app.task(name="siraloom.check_license_online", autoretry_for=(), acks_late=True)
    def check_license_online():
        """Only for a license that asks for the online check: reads the public list of canceled licenses."""
        from backend.app.infrastructure.db.session import SessionLocal
        from backend.app.platform.license_online import check_online

        from backend.app.platform.license_limits import keep_marks

        with SessionLocal() as db:
            keep_marks(db)
            contact = check_online(db, always=True)
            return {"asked": contact is not None, "canceled": bool(contact and contact.canceled_at)}

    @celery_app.task(name="siraloom.note_clock", autoretry_for=(), acks_late=True)
    def note_the_clock():
        """A clock that is set back every evening never reaches the end of a license (platform/license_clock.py)."""
        from backend.app.infrastructure.db.session import SessionLocal
        from backend.app.platform.license import current_license_state
        from backend.app.platform.license_clock import note_clock

        with SessionLocal() as db:
            note_clock(db, current_license_state())

    @celery_app.task(name="siraloom.check_resource_currency", autoretry_for=(), acks_late=True)
    def check_resource_currency():
        """Notify resource stewards when an active resource is older than its publisher's release cycle."""
        from backend.app.domain.resource_currency import notify_stale_resources
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        try:
            return {"notifications": notify_stale_resources(db)}
        finally:
            db.close()

    @celery_app.task(name="siraloom.deliver_integration_messages", autoretry_for=(), acks_late=True)
    def deliver_integration_messages():
        """Send signed results to the laboratory's LIMS / interface engine, with retries."""
        from backend.app.infrastructure.db.session import SessionLocal
        from backend.app.integration.service import deliver_pending

        db = SessionLocal()
        try:
            return deliver_pending(db)
        finally:
            db.close()

    @celery_app.task(name="siraloom.recover_abandoned_analysis_executions", autoretry_for=(), acks_late=True)
    def recover_abandoned_analysis_executions(idle_minutes: int | None = None):
        """Resume RUNNING analyses, and finalize cancellations, that no worker executes.

        After a worker start the short ``idle_minutes`` applies: what the stopped worker was doing goes on at once.

        Broker redelivery cannot recover a task whose message was lost in a worker
        restart. The execution advisory lock is held by a worker for the whole
        execution, so acquiring it here proves no worker owns the analysis; the
        lock is kept while the recovery commits, which fences a late redelivery.
        """
        from datetime import datetime, timedelta, timezone
        from sqlalchemy import select, text
        from backend.app.domain.enums import AnalysisStatus
        from backend.app.infrastructure.db.models import Analysis
        from backend.app.infrastructure.db.session import SessionLocal, engine
        from backend.app.workflows.execution_recovery import recover_abandoned_execution

        if engine.dialect.name != "postgresql":
            # Liveness is proven only by the PostgreSQL execution lock.
            return {"inspected": 0, "recovered": []}
        stale_after = timedelta(minutes=max(1, idle_minutes or settings.analysis_execution_stale_minutes))
        db = SessionLocal()
        recovered = []
        inspected = 0
        try:
            candidate_ids = list(db.scalars(
                select(Analysis.id).where(
                    Analysis.status.in_([AnalysisStatus.RUNNING, AnalysisStatus.CANCEL_REQUESTED])
                )
            ))
            db.rollback()
            for analysis_id in candidate_ids:
                inspected += 1
                lock_key = _analysis_execution_lock_key(analysis_id)
                with engine.connect() as lock_connection:
                    acquired = bool(lock_connection.execute(
                        text("SELECT pg_try_advisory_lock(:lock_key)"), {"lock_key": lock_key}
                    ).scalar_one())
                    lock_connection.commit()
                    if not acquired:
                        continue
                    try:
                        outcome = recover_abandoned_execution(
                            db, analysis_id, now=datetime.now(timezone.utc), stale_after=stale_after
                        )
                    finally:
                        lock_connection.execute(
                            text("SELECT pg_advisory_unlock(:lock_key)"), {"lock_key": lock_key}
                        )
                        lock_connection.commit()
                if outcome is None:
                    continue
                recovered.append(outcome)
                if outcome["action"] == "REQUEUED":
                    try:
                        publish_analysis_dispatch(outcome["dispatch_id"])
                    except Exception:
                        # The PENDING dispatch stays in the durable outbox; the
                        # outbox relay publishes it on its next pass.
                        pass
            from backend.app.application.case_followups import lost_followups

            lost = lost_followups(db, older_than=datetime.now(timezone.utc) - stale_after)
            db.rollback()
            for analysis_id in lost:
                _start_case_followups(str(analysis_id))
            return {"inspected": inspected, "recovered": recovered, "followups_restarted": [str(i) for i in lost]}
        finally:
            db.close()

    @celery_app.task(name="siraloom.archive_analyses", autoretry_for=(), acks_late=True)
    def archive_analyses():
        """Archive the analyses a person marked, and those older than ARCHIVE_AFTER_DAYS."""
        import time

        from sqlalchemy import select, text

        from backend.app.domain.analysis_archive import (
            ArchiveError, due_analyses, reclaim_space, remove_bulk_rows, request_archive,
        )
        from backend.app.infrastructure.db.models import Analysis
        from backend.app.infrastructure.db.session import SessionLocal, engine

        # One at a time, and in slices: a genome takes long, and its place is needed by reports and results of other cases.
        lock = None
        if engine.dialect.name == "postgresql":
            lock = engine.connect()
            if not lock.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": _analysis_execution_lock_key("archive")}).scalar_one():
                lock.close()
                return {"archived": [], "status": "ALREADY_RUNNING"}
            lock.commit()
        results, until = [], time.monotonic() + ARCHIVE_SLICE_SECONDS
        try:
            with SessionLocal() as db:
                for analysis in due_analyses(db, settings.archive_after_days):
                    try:
                        request_archive(db, analysis, actor_type="SYSTEM", actor_id="ARCHIVE_AFTER_DAYS")
                        db.commit()
                    except ArchiveError:
                        db.rollback()
                for analysis_id in db.scalars(select(Analysis.id).where(
                        Analysis.archive["status"].as_string() == "REQUESTED")).all():
                    results.append(remove_bulk_rows(db, analysis_id, until=until))
                    if results[-1]["status"] == "MORE":
                        break
        finally:
            if lock is not None:
                lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _analysis_execution_lock_key("archive")})
                lock.close()
        if results and results[-1]["status"] == "MORE":
            archive_analyses.apply_async(countdown=2)
        elif any(r["status"] == "DONE" for r in results):
            reclaim_space(engine)
        return {"archived": results}

    @celery_app.task(name="siraloom.tell_the_staff", autoretry_for=(), acks_late=True)
    def tell_the_staff():
        """New messages about finished and stopped analyses; then the emails that wait. One run at a time."""
        from sqlalchemy import text

        from backend.app.application.email_messages import announce_analyses, send_waiting
        from backend.app.infrastructure.db.session import SessionLocal, engine

        lock = None
        if engine.dialect.name == "postgresql":
            lock = engine.connect()
            if not lock.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": _analysis_execution_lock_key("staff-messages")}).scalar_one():
                lock.close()
                return {"status": "ALREADY_RUNNING"}
            lock.commit()
        try:
            with SessionLocal() as db:
                return {"new_messages": announce_analyses(db), "email": send_waiting(db)}
        finally:
            if lock is not None:
                lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _analysis_execution_lock_key("staff-messages")})
                lock.close()

    @celery_app.task(name="siraloom.erase_patient_data", autoretry_for=(), acks_late=True)
    def erase_patient_data():
        """Carry out requested erasures, one at a time, and go on with those an outage interrupted."""
        from sqlalchemy import text

        from backend.app.application.patient_erasure import advance_erasure, open_erasures
        from backend.app.infrastructure.db.session import SessionLocal, engine

        lock = None
        if engine.dialect.name == "postgresql":
            lock = engine.connect()
            if not lock.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": _analysis_execution_lock_key("erasure")}).scalar_one():
                lock.close()
                return {"status": "ALREADY_RUNNING"}
            lock.commit()
        try:
            with SessionLocal() as db:
                return {"erasures": {str(i): advance_erasure(db, i) for i in open_erasures(db)}}
        finally:
            if lock is not None:
                lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _analysis_execution_lock_key("erasure")})
                lock.close()

    @celery_app.task(name="siraloom.start_waiting_analyses", autoretry_for=(), acks_late=True)
    def start_waiting_analyses_task():
        """Start analyses that were refused only for lack of disk space, once there is room."""
        from backend.app.api.v1.analyses import start_waiting_analyses
        from backend.app.infrastructure.db.session import SessionLocal

        with SessionLocal() as db:
            return {"started": start_waiting_analyses(db)}

    def _message_was_used_up(db, analysis) -> bool:
        """The task of the current dispatch ended normally, and the analysis still waits for it: nobody else will come."""
        from datetime import datetime, timedelta, timezone
        from uuid import UUID

        from backend.app.infrastructure.db.models import AnalysisDispatch

        try:
            dispatch = db.get(AnalysisDispatch, UUID(str(analysis.queue_task_id)))
        except ValueError:
            return False
        if dispatch is None or dispatch.status != "PUBLISHED" or dispatch.published_at is None or str(analysis.status) != "QUEUED":
            return False
        published = dispatch.published_at if dispatch.published_at.tzinfo else dispatch.published_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - published < timedelta(minutes=2) or celery_app.AsyncResult(str(dispatch.id)).state != "SUCCESS":
            return False
        dispatch.status = "PENDING"
        db.commit()
        return True

    @celery_app.task(name="siraloom.recover_orphaned_analysis_dispatches", autoretry_for=(), acks_late=True)
    def recover_orphaned_analysis_dispatches():
        """Recover only definitively failed/revoked Celery dispatches.

        Each candidate analysis is row-locked before its Celery state is inspected
        and replacement dispatch is attempted. This prevents two scheduler
        instances from concurrently replacing the same failed queue task.

        A QUEUED task whose broker/backend state is PENDING is deliberately left
        untouched because PENDING does not prove that the task is absent. This
        prevents a scheduler from creating duplicate laboratory analyses.
        """
        from sqlalchemy import select
        from backend.app.domain.enums import AnalysisStatus
        from backend.app.infrastructure.audit.service import AuditService
        from backend.app.infrastructure.db.models import Analysis, AnalysisDispatch
        from backend.app.infrastructure.db.session import SessionLocal

        db = SessionLocal()
        recovered = 0
        stuck: list[str] = []
        inspected = 0
        try:
            queued_ids = list(db.scalars(
                select(Analysis.id).where(
                    Analysis.status == AnalysisStatus.QUEUED,
                    Analysis.queue_task_id.is_not(None),
                )
            ))
            for analysis_id in queued_ids:
                analysis = db.get(Analysis, analysis_id, with_for_update=True)
                if analysis is None:
                    continue
                # New dispatches are owned by the durable outbox relay. The
                # legacy scanner remains only for analyses created before 0036.
                dispatch_exists = db.scalars(
                    select(AnalysisDispatch.id).where(
                        AnalysisDispatch.analysis_id == analysis.id
                    )
                ).first()
                if dispatch_exists is not None:
                    if _message_was_used_up(db, analysis):
                        stuck.append(analysis.queue_task_id)
                    continue
                if (
                    analysis.status != AnalysisStatus.QUEUED
                    or analysis.queue_task_id is None
                ):
                    continue

                inspected += 1
                previous_task_id = str(analysis.queue_task_id)
                task_state = celery_app.AsyncResult(previous_task_id).state
                if task_state not in {"FAILURE", "REVOKED"}:
                    continue

                # Legacy analyses predate AnalysisDispatch. Convert the
                # orphaned queue ownership into the same durable outbox used by
                # every current analysis instead of publishing a task directly.
                # The old task is already definitively dead, so a new dispatch
                # generation can safely take ownership under this row lock.
                from uuid import uuid4
                from sqlalchemy import func

                next_generation = (
                    db.scalar(
                        select(func.coalesce(func.max(AnalysisDispatch.dispatch_generation), 0))
                        .where(AnalysisDispatch.analysis_id == analysis.id)
                    )
                    or 0
                ) + 1
                dispatch = AnalysisDispatch(
                    id=uuid4(),
                    analysis_id=analysis.id,
                    dispatch_generation=next_generation,
                    status="PENDING",
                    task_id=None,
                    attempts=0,
                    last_error=None,
                    published_at=None,
                )
                analysis.queue_task_id = str(dispatch.id)
                db.add(dispatch)
                db.add(analysis)
                AuditService(db).record(
                    event_type="ANALYSIS_DISPATCH_RECOVERED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="celery-recovery",
                    operation="RECOVER_QUEUED_DISPATCH",
                    payload={
                        "previous_task_id": previous_task_id,
                        "replacement_dispatch_id": str(dispatch.id),
                        "dispatch_generation": next_generation,
                        "celery_state": task_state,
                        "recovery_mode": "LEGACY_TO_DURABLE_OUTBOX",
                    },
                )
                db.commit()

                try:
                    published_task_id = publish_analysis_dispatch(dispatch.id)
                except Exception as exc:
                    AuditService(db).record(
                        event_type="ANALYSIS_DISPATCH_RECOVERY_FAILURE",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SYSTEM",
                        actor_id="celery-recovery",
                        operation="RECOVER_QUEUED_DISPATCH",
                        reason=str(exc),
                        payload={
                            "previous_task_id": previous_task_id,
                            "replacement_dispatch_id": str(dispatch.id),
                            "celery_state": task_state,
                            "error_type": type(exc).__name__,
                        },
                    )
                    continue

                if published_task_id:
                    recovered += 1

            db.commit()
            for dispatch_id in stuck:
                from uuid import UUID

                celery_app.AsyncResult(str(dispatch_id)).forget()
                if publish_analysis_dispatch(UUID(str(dispatch_id))):
                    recovered += 1
            return {"inspected": inspected, "recovered": recovered}
        finally:
            db.close()

    @celery_app.task(bind=True, autoretry_for=(), acks_late=True)
    def run_case_export_task(self, export_id: str):
        from uuid import UUID
        from backend.app.infrastructure.db.session import SessionLocal, engine
        from backend.app.reporting.export_task import run_case_export

        redelivered = bool((self.request.delivery_info or {}).get("redelivered"))
        is_retry = self.request.retries > 0
        # Keep the PostgreSQL session-level advisory lock on a dedicated,
        # checked-out connection for the full export task. ORM commits can
        # return a Session connection to the pool while its session lock remains.
        claim_lock_connection = (
            engine.connect() if engine.dialect.name == "postgresql" else None
        )
        claim_db = SessionLocal()
        try:
            claim_options = (
                {"lock_connection": claim_lock_connection}
                if claim_lock_connection is not None
                else {}
            )
            claimed = _claim_case_export_execution(
                claim_db,
                UUID(export_id),
                task_id=self.request.id,
                allow_running=redelivered or is_retry,
                **claim_options,
            )
            if not claimed:
                return {"export_id": export_id, "status": "ALREADY_CLAIMED_OR_TERMINAL"}
            run_case_export(UUID(export_id))
            return {"export_id": export_id, "status": "completed"}
        finally:
            claim_db.close()
            if claim_lock_connection is not None:
                lock_key = claim_lock_connection.info.pop(
                    "siraloom_case_export_execution_lock_key", None
                )
                try:
                    if lock_key is not None:
                        from sqlalchemy import text

                        claim_lock_connection.execute(
                            text("SELECT pg_advisory_unlock(:lock_key)"),
                            {"lock_key": lock_key},
                        ).scalar_one()
                        claim_lock_connection.commit()
                except Exception:
                    # A disconnected PostgreSQL session releases its locks once
                    # the server detects the disconnect. Do not mask task errors.
                    claim_lock_connection.invalidate()
                finally:
                    claim_lock_connection.close()

    def _resource_staging_dispatch_matches(row, task_id: str | None) -> bool:
        """Fence resource staging against missing/stale broker dispatch identities."""
        if not isinstance(task_id, str) or not task_id.strip():
            return False
        metadata = dict(getattr(row, "metadata_json", None) or {})
        dispatch = dict(metadata.get("staging_dispatch") or {})
        status = str(dispatch.get("status") or "").upper()
        if dispatch.get("task_id") != task_id:
            return False
        if status in {"QUEUING", "PUBLISHED", "RUNNING"}:
            return True
        # A redelivery after the state/artifact commit is still the same
        # capability. Permit its idempotent terminal response, but only when
        # both durable records agree that this exact dispatch completed.
        return status == "COMPLETED" and getattr(row, "status", None) == "STAGED"


    @celery_app.task(bind=True, name="siraloom.stage_resource_release", autoretry_for=(), acks_late=True, max_retries=3)
    def run_resource_staging_task(self, staging_id: str):
        from pathlib import Path
        from uuid import UUID
        from datetime import datetime, timezone
        from backend.app.config import settings
        from backend.app.domain.resource_staging import (
            ResourceStagingError,
            _declared_local_source_path,
            local_staging_source_allowed,
            cleanup_staging_temporary_files,
            prepare_staging,
            recover_interrupted_staging,
            stage_resource_release,
            transition_staging,
            validate_staging_destination,
        )
        from backend.app.infrastructure.db.models import Resource, ResourceStaging
        from backend.app.infrastructure.db.session import SessionLocal, engine

        staging_uuid = UUID(staging_id)
        # A matching dispatch ID fences stale generations, while this dedicated
        # PostgreSQL session lock fences duplicate deliveries of that same ID.
        # Keep the connection checked out across stage_resource_release(), which
        # commits multiple times and would otherwise release a Session-owned lock.
        staging_lock_connection = (
            engine.connect() if engine.dialect.name == "postgresql" else None
        )
        staging_lock_key = None
        db = SessionLocal()
        try:
            if staging_lock_connection is not None:
                from sqlalchemy import text

                staging_lock_key = int.from_bytes(
                    hashlib.sha256(
                        f"resource-staging:{staging_uuid}".encode("utf-8")
                    ).digest()[:8],
                    byteorder="big",
                    signed=True,
                )
                lock_acquired = bool(
                    staging_lock_connection.execute(
                        text("SELECT pg_try_advisory_lock(:lock_key)"),
                        {"lock_key": staging_lock_key},
                    ).scalar_one()
                )
                staging_lock_connection.commit()
                if not lock_acquired:
                    return {
                        "staging_id": staging_id,
                        "status": "ALREADY_CLAIMED",
                    }
                staging_lock_connection.info[
                    "siraloom_resource_staging_execution_lock_key"
                ] = staging_lock_key

            row = db.get(ResourceStaging, staging_uuid, with_for_update=True)
            if row is None:
                return {"staging_id": staging_id, "status": "NOT_FOUND"}
            if not _resource_staging_dispatch_matches(row, self.request.id):
                return {"staging_id": staging_id, "status": "REJECTED_STALE_DISPATCH"}
            if row.status == "STAGED":
                return {"staging_id": staging_id, "status": "STAGED"}
            if row.status == "STAGING":
                recover_interrupted_staging(db, row)
                db.commit()
                db.refresh(row)
            if row.status in {"DISCOVERED", "PREFLIGHT_FAILED"} or (
                row.status == "INTEGRITY_FAILED" and bool((row.metadata_json or {}).get("retryable"))
            ):
                prepare_staging(db, row)
                db.commit()
                db.refresh(row)
            if row.status != "READY_TO_STAGE":
                return {"staging_id": staging_id, "status": row.status, "error_code": row.error_code}

            resource = db.get(Resource, row.resource_id)
            if resource is None or resource.version != row.resource_version:
                transition_staging(
                    db, row, "INVALID",
                    error_code="RESOURCE_VERSION_MISMATCH",
                    error_message="Registered resource version no longer matches the staging record.",
                )
                db.commit()
                return {"staging_id": staging_id, "status": row.status, "error_code": row.error_code}

            validate_staging_destination(
                row,
                resource,
                organization_resource_root=settings.resource_cache_root,
            )

            cleanup_staging_temporary_files(row)
            metadata = dict(row.metadata_json or {})
            metadata["staging_dispatch"] = {
                **dict(metadata.get("staging_dispatch") or {}),
                "status": "RUNNING",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "task_id": str(self.request.id or ""),
            }
            row.metadata_json = metadata
            db.add(row)
            db.commit()

            access_method = str(resource.access_method or "").strip().upper()
            local_source_path = None
            if access_method in {"LOCAL", "FILE", "LOCAL_ONLY"}:
                local_source_path = _declared_local_source_path(row.source_uri)
                if local_source_path is None:
                    raise ResourceStagingError("Local staging source URI is invalid.", code="LOCAL_SOURCE_INVALID")
                if not local_staging_source_allowed(local_source_path, destination=row.destination_uri, resource_type=resource.resource_type, organization_id=resource.organization_id):
                    raise ResourceStagingError("Local staging source is outside RESOURCE_STAGING_LOCAL_SOURCE_ROOTS.", code="LOCAL_SOURCE_POLICY_REJECTED", outcome="RESOURCE_REJECTED")
            allowed_hosts = {
                item.strip().lower().rstrip(".")
                for item in settings.resource_staging_allowed_hosts.replace(";", ",").split(",")
                if item.strip()
            }
            staged = stage_resource_release(
                db,
                row,
                local_source_path=local_source_path,
                max_remote_bytes=settings.resource_staging_max_bytes,
                timeout_seconds=settings.resource_staging_timeout_seconds,
                allowed_hosts=allowed_hosts,
            )
            metadata = dict(staged.metadata_json or {})
            metadata["staging_dispatch"] = {
                **dict(metadata.get("staging_dispatch") or {}),
                "status": "COMPLETED" if staged.status == "STAGED" else "FAILED",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }
            staged.metadata_json = metadata
            db.add(staged)
            db.commit()
            return {
                "staging_id": staging_id,
                "status": staged.status,
                "observed_sha256": staged.observed_sha256,
                "observed_size_bytes": staged.observed_size_bytes,
                "error_code": staged.error_code,
            }
        except ResourceStagingError as exc:
            current = db.get(ResourceStaging, staging_uuid, with_for_update=True)
            if current is not None:
                if current.status == "STAGING":
                    recover_interrupted_staging(db, current)
                    db.flush()
                if current.status == "READY_TO_STAGE":
                    transition_staging(
                        db, current, "PREFLIGHT_FAILED",
                        error_code=exc.code,
                        error_message=str(exc),
                    )
                metadata = dict(current.metadata_json or {})
                metadata["staging_dispatch"] = {
                    **dict(metadata.get("staging_dispatch") or {}),
                    "status": "FAILED",
                    "error": str(exc),
                    "error_code": exc.code,
                    "retryable": bool(exc.retryable),
                }
                current.metadata_json = metadata
                db.add(current)
                db.commit()
            return {"staging_id": staging_id, "status": current.status if current else "NOT_FOUND", "error_code": exc.code}
        except Exception as exc:
            db.rollback()
            # retry(exc=…) raises the error itself after the last attempt, never MaxRetriesExceededError.
            if self.request.retries < self.max_retries:
                raise self.retry(exc=exc, countdown=30)
            current = db.get(ResourceStaging, staging_uuid, with_for_update=True)
            if current is not None:
                if current.status == "STAGING":
                    recover_interrupted_staging(db, current)
                if current.status == "READY_TO_STAGE":
                    transition_staging(
                        db, current, "PREFLIGHT_FAILED",
                        error_code="STAGING_UNEXPECTED_ERROR",
                        error_message=str(exc),
                    )
                metadata = dict(current.metadata_json or {})
                metadata["staging_dispatch"] = {
                    **dict(metadata.get("staging_dispatch") or {}),
                    "status": "FAILED",
                    "error": str(exc),
                    "error_code": "STAGING_UNEXPECTED_ERROR",
                    "retryable": False,
                }
                current.metadata_json = metadata
                db.add(current)
                db.commit()
            return {"staging_id": staging_id, "status": current.status if current else "NOT_FOUND", "error_code": "STAGING_UNEXPECTED_ERROR"}
        finally:
            db.close()
            if staging_lock_connection is not None:
                lock_key = staging_lock_connection.info.pop(
                    "siraloom_resource_staging_execution_lock_key", None
                )
                try:
                    if lock_key is not None:
                        from sqlalchemy import text

                        staging_lock_connection.execute(
                            text("SELECT pg_advisory_unlock(:lock_key)"),
                            {"lock_key": lock_key},
                        ).scalar_one()
                        staging_lock_connection.commit()
                except Exception:
                    # If the worker lost its database connection, PostgreSQL
                    # releases the session lock when it observes disconnect.
                    staging_lock_connection.invalidate()
                finally:
                    staging_lock_connection.close()


    def _resource_qualification_dispatch_matches(row, task_id):
        checks = dict(getattr(row, "checks_json", None) or {})
        dispatch = dict(checks.get("dispatch") or {})
        return bool(task_id and dispatch.get("task_id") == task_id and
                    str(dispatch.get("status") or "").upper() in {"QUEUING", "PUBLISHED", "RUNNING"})


    @celery_app.task(bind=True, name="siraloom.qualify_resource", autoretry_for=(), acks_late=True, max_retries=3)
    def run_resource_qualification_task(self, qualification_id):
        from datetime import datetime, timezone
        from uuid import UUID
        from sqlalchemy import select, text
        from backend.app.domain.resource_qualification import qualify_resource as run_qualification
        from backend.app.domain.resources import qualify_resource_version
        from backend.app.infrastructure.audit.service import AuditService
        from backend.app.infrastructure.db.models import Resource, ResourceQualification, ResourceStaging
        from backend.app.infrastructure.db.session import SessionLocal, engine
        qid=UUID(qualification_id)
        lock=engine.connect() if engine.dialect.name == "postgresql" else None
        key=None
        db=SessionLocal()
        try:
            if lock is not None:
                key=int.from_bytes(hashlib.sha256(f"resource-qualification:{qid}".encode()).digest()[:8],"big",signed=True)
                acquired=bool(lock.execute(text("SELECT pg_try_advisory_lock(:lock_key)"),{"lock_key":key}).scalar_one())
                lock.commit()
                if not acquired:
                    return {"qualification_id":qualification_id,"status":"ALREADY_CLAIMED"}
            q=db.get(ResourceQualification,qid,with_for_update=True)
            if q is None:
                return {"qualification_id":qualification_id,"status":"NOT_FOUND"}
            if not _resource_qualification_dispatch_matches(q,self.request.id):
                return {"qualification_id":qualification_id,"status":"REJECTED_STALE_DISPATCH"}
            if q.status in {"QUALIFIED","BLOCKED"}:
                return {"qualification_id":qualification_id,"status":q.status}
            if q.status not in {"QUEUED","RUNNING"}:
                return {"qualification_id":qualification_id,"status":q.status}
            checks=dict(q.checks_json or {})
            dispatch=dict(checks.get("dispatch") or {})
            dispatch.update({"status":"RUNNING","started_at":datetime.now(timezone.utc).isoformat()})
            checks.update({"execution_status":"RUNNING","dispatch":dispatch})
            q.status="RUNNING"; q.checks_json=checks; db.add(q); db.commit()
            resource=db.get(Resource,q.resource_id)
            if resource is None:
                raise RuntimeError("Qualification resource no longer exists")
            staging=db.scalar(select(ResourceStaging).where(
                ResourceStaging.resource_id==resource.id,
                ResourceStaging.resource_version==resource.version
            ).order_by(ResourceStaging.updated_at.desc(),ResourceStaging.created_at.desc()).limit(1))
            result=run_qualification(resource,staging=staging,qualification_version=q.qualification_version)
            saved=qualify_resource_version(db,resource_id=resource.id,
                qualification_version=result.qualification_version,checks=result.checks,qualified_by=q.qualified_by)
            checks=dict(saved.checks_json or {})
            checks.update({"execution_status":"COMPLETED","dispatch":{
                **dispatch,"status":"COMPLETED","completed_at":datetime.now(timezone.utc).isoformat()}})
            saved.checks_json=checks; db.add(saved)
            AuditService(db).record(event_type="RESOURCE_QUALIFICATION_RECORDED",case_id=None,
                analysis_id=None,actor_type="SYSTEM",actor_id="celery",
                subject_type="RESOURCE",subject_id=str(resource.id),operation="QUALIFY",
                before_state={"status":"RUNNING"},
                after_state={"status":resource.status,"qualification_id":str(saved.id),
                    "qualification_version":saved.qualification_version,"qualification_status":saved.status,
                    "passed":result.passed,"outcome":result.checks.get("qualification_outcome")},
                workflow={"domain":"resource_registry",
                    "organization_id":str(resource.organization_id) if resource.organization_id else None})
            db.commit()
            return {"qualification_id":qualification_id,"status":saved.status,"passed":result.passed}
        except Exception as exc:
            db.rollback()
            # retry(exc=…) raises the error itself after the last attempt, never MaxRetriesExceededError.
            if self.request.retries < self.max_retries:
                raise self.retry(exc=exc,countdown=30)
            current=db.get(ResourceQualification,qid,with_for_update=True)
            if current is not None and _resource_qualification_dispatch_matches(current,self.request.id):
                checks=dict(current.checks_json or {})
                checks.update({"execution_status":"FAILED","passed":None,
                    "error":{"code":"QUALIFICATION_EXECUTION_FAILED","error_type":type(exc).__name__},
                    "dispatch":{**dict(checks.get("dispatch") or {}),"status":"FAILED",
                        "retryable":True,"failed_at":datetime.now(timezone.utc).isoformat()}})
                current.status="FAILED"; current.checks_json=checks; db.add(current); db.commit()
            return {"qualification_id":qualification_id,"status":"FAILED",
                    "error_code":"QUALIFICATION_EXECUTION_FAILED"}
        finally:
            db.close()
            if lock is not None:
                try:
                    if key is not None:
                        lock.execute(text("SELECT pg_advisory_unlock(:lock_key)"),{"lock_key":key}).scalar_one()
                        lock.commit()
                except Exception:
                    lock.invalidate()
                finally:
                    lock.close()


    @celery_app.task(name="siraloom.recover_lost_checks", autoretry_for=(), acks_late=True)
    def recover_lost_checks(idle_minutes: int = 5):
        """Checks of uploads and gene rankings whose worker is gone; the queue would bring them back after an hour or never."""
        from backend.app.infrastructure.db.session import SessionLocal, engine
        from backend.app.infrastructure.queue.lost_checks import lost_rankings, lost_validations
        if engine.dialect.name != "postgresql":
            return {"validations": 0, "rankings": 0}
        with SessionLocal() as db:
            validations = lost_validations(db, idle_minutes=idle_minutes)
            rankings = lost_rankings(db, idle_minutes=idle_minutes)
        for dispatch_id in validations:
            publish_artifact_validation_dispatch(dispatch_id)
        for run_id in rankings:
            run_phenotype_prioritisation_task.delay(str(run_id))
        return {"validations": len(validations), "rankings": len(rankings)}
    @celery_app.task(name="siraloom.recover_interrupted_resource_jobs", autoretry_for=(), acks_late=True)
    def recover_interrupted_resource_jobs():
        from backend.app.infrastructure.db.session import SessionLocal, engine
        from backend.app.infrastructure.queue.resource_job_recovery import recover_resource_jobs

        if engine.dialect.name != "postgresql":
            return {"restarted": 0, "given_up": 0}
        tasks = {"resource-qualification": run_resource_qualification_task, "resource-staging": run_resource_staging_task}
        with SessionLocal() as db:
            return recover_resource_jobs(
                db, send=lambda kind, record_id, task_id: tasks[kind].apply_async(args=[record_id], task_id=task_id))

    @celery_app.task(name="siraloom.advance_data_source_install", autoretry_for=(), acks_late=True)
    def advance_data_source_install_task(install_id: str):
        from uuid import UUID as _UUID

        from sqlalchemy import text

        from backend.app.application.data_source_setup import advance
        from backend.app.infrastructure.db.session import SessionLocal, engine

        # Reading and unpacking a source takes minutes to hours; the session lock keeps a second worker out and is
        # released by the database when this one is stopped, so the next run starts that step again.
        lock = engine.connect() if engine.dialect.name == "postgresql" else None
        key = int.from_bytes(hashlib.sha256(f"data-source-install:{install_id}".encode()).digest()[:8], "big", signed=True)
        try:
            if lock is not None:
                acquired = lock.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}).scalar_one()
                lock.commit()
                if not acquired:
                    return {"install_id": install_id, "status": "ALREADY_CLAIMED"}
            with SessionLocal() as db:
                return {"install_id": install_id, "status": advance(db, _UUID(install_id))}
        finally:
            if lock is not None:
                try:
                    lock.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
                    lock.commit()
                except Exception:  # noqa: BLE001 - a lost connection has released the lock already
                    lock.invalidate()
                finally:
                    lock.close()

    @celery_app.task(name="siraloom.advance_data_source_installs", autoretry_for=(), acks_late=True)
    def advance_data_source_installs():
        from backend.app.application.data_source_setup import open_installs
        from backend.app.infrastructure.db.session import SessionLocal

        with SessionLocal() as db:
            waiting = open_installs(db)
        for install_id in waiting:
            advance_data_source_install_task.apply_async(args=[str(install_id)], expires=30)
        return {"open": len(waiting)}

    @celery_app.task(name="siraloom.run_phenotype_prioritisation", autoretry_for=(), acks_late=True)
    def run_phenotype_prioritisation_task(run_id: str):
        from uuid import UUID as _UUID

        from backend.app.application.phenotype_prioritisation import execute_run
        from backend.app.infrastructure.db.one_at_a_time import held_during_the_job
        from backend.app.infrastructure.db.session import SessionLocal, engine

        # The lock lasts as long as the work: whoever gets it knows that no other worker ranks this case, so a run that a
        # stopped worker left behind is started again instead of reading "running" for hours.
        with held_during_the_job(engine, "phenotype-run", run_id) as mine:
            if not mine:
                return {"run_id": run_id, "status": "ALREADY_CLAIMED"}
            with SessionLocal() as db:
                run = execute_run(db, _UUID(run_id), take_over=engine.dialect.name == "postgresql")
                return {"run_id": run_id, "status": getattr(run, "status", None)}

    @celery_app.task(name="siraloom.run_sample_identity_qc", autoretry_for=(), acks_late=True)
    def run_sample_identity_qc_task(analysis_id: str, max_trio_error_rate: float | None = None, only_if_missing: bool = False):
        from uuid import UUID as _UUID

        from backend.app.application.case_followups import identity_checked
        from backend.app.domain.sample_identity_qc import SampleIdentityQCError, run_for_analysis
        from backend.app.infrastructure.db.deadlock import repeat_on_deadlock
        from backend.app.infrastructure.db.one_at_a_time import wait_for_turn
        from backend.app.infrastructure.db.session import SessionLocal

        with SessionLocal() as db:
            def check_once():
                wait_for_turn(db, "sample-identity", analysis_id)
                if only_if_missing and identity_checked(db, _UUID(analysis_id)):
                    db.rollback()
                    return {"analysis_id": analysis_id, "status": "ALREADY_CHECKED"}  # delivered twice
                return run_for_analysis(db, _UUID(analysis_id), max_trio_error_rate=max_trio_error_rate)

            try:
                return repeat_on_deadlock(db, check_once)
            except Exception as exc:
                # A failed check must be visible to the laboratory, not only in the worker log.
                db.rollback()
                from backend.app.infrastructure.audit.service import AuditService
                from backend.app.infrastructure.db.models import Analysis as _Analysis

                analysis = db.get(_Analysis, _UUID(analysis_id))
                AuditService(db).record(
                    event_type="SAMPLE_IDENTITY_QC_FAILED", case_id=analysis.case_id if analysis else None,
                    analysis_id=_UUID(analysis_id), actor_type="SYSTEM", actor_id="sample-identity-qc",
                    reason=str(exc)[:2000],
                    payload={"error_type": type(exc).__name__, "expected": isinstance(exc, SampleIdentityQCError)},
                )
                db.commit()
                return {"analysis_id": analysis_id, "status": "FAILED", "error": str(exc)}

    @celery_app.task(name="siraloom.import_family_genotypes", autoretry_for=(), acks_late=True)
    def import_family_genotypes_task(analysis_id: str, actor_id: str | None = None):
        from uuid import UUID as _UUID

        from backend.app.domain.family_genotypes import (
            FamilyGenotypeError, family_import_state, import_family_genotypes, record_family_import_failure,
        )
        from backend.app.infrastructure.db.deadlock import repeat_on_deadlock
        from backend.app.infrastructure.db.one_at_a_time import wait_for_turn
        from backend.app.infrastructure.db.session import SessionLocal

        with SessionLocal() as db:
            def read_once():
                wait_for_turn(db, "family-genotypes", analysis_id)
                if actor_id is None and family_import_state(db, _UUID(analysis_id))["status"] != "NOT_RUN":
                    db.rollback()
                    return {"analysis_id": analysis_id, "status": "ALREADY_READ"}  # asked for or delivered twice
                return import_family_genotypes(db, _UUID(analysis_id), actor_id=actor_id)

            try:
                return repeat_on_deadlock(db, read_once)
            except FamilyGenotypeError as exc:
                db.rollback()
                record_family_import_failure(db, _UUID(analysis_id), str(exc), actor_id=actor_id)
                return {"analysis_id": analysis_id, "status": "FAILED", "error": str(exc)}
            except Exception as exc:  # noqa: BLE001 - the page must say it failed, not wait for ever
                db.rollback()
                record_family_import_failure(db, _UUID(analysis_id), f"Unexpected error ({type(exc).__name__})", actor_id=actor_id)
                raise

    def _start_case_followups(analysis_id: str) -> None:
        """Never lets a follow-up touch the finished analysis: its own session, every error only logged."""
        import logging
        from uuid import UUID as _UUID

        from backend.app.application.case_followups import start_followups
        from backend.app.infrastructure.db.session import SessionLocal

        try:
            with SessionLocal() as db:
                start_followups(db, _UUID(analysis_id), family_task=import_family_genotypes_task, identity_task=run_sample_identity_qc_task,
                                prioritisation_task=run_phenotype_prioritisation_task)
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).exception("follow-up work of analysis %s could not be started", analysis_id)

else:
    class _UnavailableTask:
        def delay(self, *_args, **_kwargs):
            raise RuntimeError("Celery is not installed. Install production dependencies before starting background jobs.")
    class _UnavailableCeleryApp:
        pass
    celery_app = _UnavailableCeleryApp()
    run_analysis_task = _UnavailableTask()
    run_case_export_task = _UnavailableTask()
    run_resource_staging_task = _UnavailableTask()
    run_resource_qualification_task = _UnavailableTask()
    run_phenotype_prioritisation_task = _UnavailableTask()
    advance_data_source_install_task = _UnavailableTask()
    run_sample_identity_qc_task = _UnavailableTask()
    import_family_genotypes_task = _UnavailableTask()
    discover_scientific_resources = _UnavailableTask()
