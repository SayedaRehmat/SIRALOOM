"""A stopped worker must not leave a data source "being checked" for ever (seen on a laboratory's first installation)."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Base, ResourceQualification, ResourceStaging
from backend.app.infrastructure.queue import resource_job_recovery as recovery

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def db(monkeypatch):
    from backend.app.infrastructure.audit import service

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[ResourceQualification.__table__, ResourceStaging.__table__])
    monkeypatch.setattr(service.AuditService, "record", lambda self, **kw: None)
    with Session(engine) as session:
        yield session


def _qualification(db, *, started, restarts=0):
    row = ResourceQualification(id=uuid4(), resource_id=uuid4(), qualification_version="v1", status="RUNNING", qualified_by=uuid4(),
                                checks_json={"dispatch": {"task_id": "t1", "status": "RUNNING", "started_at": started.isoformat(), "restarts": restarts}})
    db.add(row)
    db.commit()
    return row


def _staging(db, *, started, restarts=0):
    row = ResourceStaging(id=uuid4(), resource_id=uuid4(), resource_version="1", staging_key="k", source_uri="s", destination_uri="d",
                          storage_backend="LOCAL", status="STAGING", started_at=started,
                          metadata_json={"staging_dispatch": {"task_id": "t2", "status": "PUBLISHED", "restarts": restarts}})
    db.add(row)
    db.commit()
    return row


def _run(db, monkeypatch, *, held=False):
    sent = []
    monkeypatch.setattr(recovery, "_is_being_worked_on", lambda *a: held)
    return recovery.recover_resource_jobs(db, send=lambda *a: sent.append(a), now=NOW), sent


def test_abandoned_jobs_are_sent_again_under_their_own_task_id(db, monkeypatch):
    q, s = _qualification(db, started=NOW - timedelta(hours=1)), _staging(db, started=NOW - timedelta(hours=1))
    result, sent = _run(db, monkeypatch)
    assert result == {"restarted": 2, "given_up": 0}
    assert sent == [("resource-qualification", str(q.id), "t1"), ("resource-staging", str(s.id), "t2")]
    assert _run(db, monkeypatch)[1] == []  # just restarted: give the worker time to pick it up


def test_a_running_or_just_started_job_is_left_alone(db, monkeypatch):
    _qualification(db, started=NOW - timedelta(hours=5))
    assert _run(db, monkeypatch, held=True)[1] == []
    db.query(ResourceQualification).delete()
    _qualification(db, started=NOW - timedelta(minutes=1))
    assert _run(db, monkeypatch)[1] == []


def test_a_job_that_keeps_stopping_the_worker_ends_with_a_clear_reason(db, monkeypatch):
    q = _qualification(db, started=NOW - timedelta(hours=1), restarts=3)
    s = _staging(db, started=NOW - timedelta(hours=1), restarts=3)
    result, sent = _run(db, monkeypatch)
    assert result == {"restarted": 0, "given_up": 2} and sent == []
    assert q.status == "FAILED" and "memory and disk" in q.checks_json["error"]["message"]
    assert s.status == "INTEGRITY_FAILED" and s.metadata_json["retryable"] is True
