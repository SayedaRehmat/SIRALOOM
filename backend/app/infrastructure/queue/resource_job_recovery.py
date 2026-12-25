"""Restart installation and qualification of data sources whose worker is gone.

Both run for minutes to hours and hold a PostgreSQL session lock while they do. When the worker is stopped or killed,
the database releases the lock but the record stays RUNNING / STAGING. The queue may deliver the job again after its
own timeout, or never (the copy it delivered while the first one was still working has already been answered). So a
record that says "running" while nobody holds its lock is started again here, a limited number of times.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

GRACE = timedelta(minutes=5)
MAX_RESTARTS = 3


def _lock_key(kind: str, record_id) -> int:
    return int.from_bytes(hashlib.sha256(f"{kind}:{record_id}".encode()).digest()[:8], "big", signed=True)


def _is_being_worked_on(db, kind: str, record_id) -> bool:
    """The lock is only tried: it is taken for this transaction and released by the commit that follows."""
    return not db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _lock_key(kind, record_id)}).scalar_one()


def _started_before(value, limit: datetime) -> bool:
    try:
        started = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    except ValueError:
        return True
    return (started if started.tzinfo else started.replace(tzinfo=timezone.utc)) < limit


def recover_resource_jobs(db, *, send, now: datetime | None = None) -> dict:
    """send(kind, record_id, task_id) puts the job on the queue again under its current task id."""
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import ResourceQualification, ResourceStaging

    now = now or datetime.now(timezone.utc)
    limit, restarted, given_up = now - GRACE, 0, 0
    jobs = [("resource-qualification", ResourceQualification, "RUNNING", "checks_json", "dispatch"),
            ("resource-staging", ResourceStaging, "STAGING", "metadata_json", "staging_dispatch")]
    for kind, model, running, column, dispatch_key in jobs:
        for record_id in list(db.scalars(select(model.id).where(model.status == running))):
            if _is_being_worked_on(db, kind, record_id):
                db.commit()
                continue
            row = db.get(model, record_id, with_for_update=True)
            details = dict(getattr(row, column) or {})
            dispatch = dict(details.get(dispatch_key) or {})
            last = dispatch.get("restarted_at") or dispatch.get("started_at") or getattr(row, "started_at", None) or row.created_at
            if row.status != running or not dispatch.get("task_id") or not _started_before(last, limit):
                db.commit()
                continue
            restarts = int(dispatch.get("restarts") or 0)
            stop = restarts >= MAX_RESTARTS
            if stop:
                message = f"The worker stopped {restarts + 1} times during this job. Check its memory and disk space, then start it again."
                dispatch.update({"status": "FAILED", "retryable": True, "failed_at": now.isoformat()})
                if kind == "resource-qualification":
                    row.status = "FAILED"
                    details.update({"execution_status": "FAILED", "passed": None,
                                    "error": {"code": "WORKER_STOPPED_REPEATEDLY", "message": message}})
                else:
                    row.status = "INTEGRITY_FAILED"
                    row.error_code, row.error_message = "WORKER_STOPPED_REPEATEDLY", message
                    details["retryable"] = True
                given_up += 1
            else:
                dispatch.update({"restarts": restarts + 1, "restarted_at": now.isoformat()})
                restarted += 1
            setattr(row, column, {**details, dispatch_key: dispatch})
            AuditService(db).record(
                event_type="RESOURCE_JOB_GIVEN_UP" if stop else "RESOURCE_JOB_RESTARTED", case_id=None, analysis_id=None,
                actor_type="SYSTEM", actor_id="resource-job-recovery", subject_type="RESOURCE", subject_id=str(row.resource_id),
                operation="RECOVER", payload={"job": kind, "record_id": str(record_id), "restarts": restarts})
            db.commit()
            if not stop:
                send(kind, str(record_id), dispatch["task_id"])
    return {"restarted": restarted, "given_up": given_up}
